"""Cloud mask providers, combining, dilation and connecting to the series. No network needed."""
import os
import tempfile
import unittest
from datetime import date, timedelta

try:
    import numpy as np
    from agro_engine.errors import AgroError
    from agro_engine.optical import cache, cloudmask
    from agro_engine.optical.cache import Cube
    from agro_engine.optical.indices import scene_indices
    from agro_engine.optical.series import time_series
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False


def bands(shape=(6, 6), scl=4, fmask=None, cs=None):
    b = {"red": np.full(shape, 1000, "uint16"), "nir": np.full(shape, 4000, "uint16"),
         "swir16": np.full(shape, 2000, "uint16"), "scl": np.full(shape, scl, "uint8")}
    if fmask is not None:
        b["fmask"] = np.asarray(fmask, "uint8")
    if cs is not None:
        b["cs_cdf"] = np.asarray(cs, "float32")
    return b


@unittest.skipUnless(HAVE, "numpy kurulu değil")
class CloudMaskTest(unittest.TestCase):
    def tearDown(self):
        cloudmask.set_default(None)

    def test_scl_matches_previous_behaviour(self):
        b = bands()
        b["scl"][0, :3] = [4, 5, 9]
        b["scl"][1, :4] = [3, 8, 10, 6]
        got = scene_indices(b, 0.0).valid
        want = np.isin(b["scl"], (4, 5))
        self.assertTrue((got == want).all())

    def test_fmask_and_cloudscore(self):
        fm = np.zeros((6, 6), "uint8")
        fm[0, 0], fm[0, 1], fm[0, 2], fm[0, 3] = 4, 2, 255, 1
        clear = cloudmask.parse("fmask4").clear(bands(fmask=fm))
        self.assertEqual(int(clear.sum()), 36 - 4)           # cloud, shadow, no data and water are not counted as clear
        cs = np.full((6, 6), 0.9, "float32")
        cs[2, 2], cs[2, 3] = 0.3, np.nan
        clear = cloudmask.parse("cloudscore").clear(bands(cs=cs))
        self.assertFalse(clear[2, 2] or clear[2, 3])
        self.assertEqual(int(clear.sum()), 34)

    def test_missing_band_explains_what_to_do(self):
        with self.assertRaises(cloudmask.MaskUnavailable) as cm:
            cloudmask.parse("fmask4").clear(bands())
        self.assertIn("attach_band", str(cm.exception))
        self.assertIsInstance(cm.exception, AgroError)       # so that the CLI can catch and print the message

    def test_dilation_grows_disk(self):
        bad = np.zeros((9, 9), bool)
        bad[4, 4] = True
        self.assertEqual(int(cloudmask.grow(bad, 1).sum()), 5)
        self.assertEqual(int(cloudmask.grow(bad, 2).sum()), 13)
        edge = np.zeros((5, 5), bool)
        edge[0, 0] = True                                     # there must be no overflow or wrap at the edge
        self.assertEqual(int(cloudmask.grow(edge, 1).sum()), 3)
        b = bands(shape=(9, 9))
        b["scl"][4, 4] = 9
        self.assertEqual(int(cloudmask.parse("scl").clear(b).sum()), 80)
        self.assertEqual(int(cloudmask.parse("scl:d1").clear(b).sum()), 76)
        self.assertEqual(cloudmask.parse("scl:d1").spec, "scl:d1")

    def test_combine_all_and_majority(self):
        fm = np.zeros((6, 6), "uint8")
        fm[0, 0] = 4                                          # only Fmask says cloud
        cs = np.full((6, 6), 0.9, "float32")
        cs[1, 1] = 0.1                                        # only CloudScore+ says cloud
        b = bands(fmask=fm, cs=cs)
        b["scl"][2, 2] = 9                                    # only SCL says cloud
        allc = cloudmask.parse("scl+fmask4+cloudscore", "all").clear(b)
        self.assertEqual(int(allc.sum()), 36 - 3)
        maj = cloudmask.parse("scl+fmask4+cloudscore", "majority").clear(b)
        self.assertEqual(int(maj.sum()), 36)                  # one vote for cloud = clear by majority
        b["scl"][0, 0] = 9                                    # two votes for cloud
        self.assertFalse(cloudmask.parse("scl+fmask4+cloudscore", "majority").clear(b)[0, 0])
        with self.assertRaises(AgroError):
            cloudmask.parse("scl+fmask4", "majority")         # with 2 providers there is no majority

    def test_parse_errors(self):
        for bad in ("sentinel", "scl:x", "scl+"):
            with self.assertRaises(AgroError):
                cloudmask.parse(bad)
        with self.assertRaises(AgroError):
            cloudmask.set_default("yok")

    def test_default_switch_reaches_scene_indices(self):
        fm = np.full((6, 6), 4, "uint8")                      # Fmask says cloud everywhere, SCL says clear
        b = bands(fmask=fm)
        self.assertTrue(scene_indices(b, 0.0).valid.all())
        cloudmask.set_default("fmask4")
        self.assertFalse(scene_indices(b, 0.0).valid.any())
        self.assertTrue(scene_indices(b, 0.0, "scl").valid.all())   # an explicit parameter overrides the default

    def test_attach_band_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "2026-05-01.npz")
            np.savez_compressed(path, **bands(), offset=np.array(0.0))
            fm = np.zeros((6, 6), "uint8")
            fm[3, 3] = 4
            cache.attach_band(path, "fmask", fm)
            arrs, off, _ = cache._read(path)
            self.assertEqual(off, 0.0)
            self.assertIn("fmask", arrs)
            self.assertIn("scl", arrs)                         # the old bands did not disappear
            self.assertFalse(cloudmask.parse("fmask4").clear(arrs)[3, 3])
            with self.assertRaises(AgroError):
                cache.attach_band(path, "fmask", np.zeros((5, 5), "uint8"))   # grid mismatch
            with self.assertRaises(AgroError):
                cache.attach_band(path, "red", fm)                             # this band cannot be added

    def test_time_series_uses_selected_mask(self):
        days = [date(2026, 5, 1) + timedelta(days=5 * i) for i in range(4)]
        arrays = {}
        for i, d in enumerate(days):
            fm = np.zeros((6, 6), "uint8")
            if i == 2:
                fm[:] = 4                                      # day 3: Fmask says fully cloudy, SCL says clear
            arrays[d] = bands(fmask=fm)
        cube = Cube(None, days, arrays, {}, {})
        field = np.ones((6, 6), bool)
        scl_obs = time_series(cube, field, haze=False, outliers=False)
        fm_obs = time_series(cube, field, haze=False, outliers=False, cloud_mask="fmask4")
        self.assertEqual([o.usable for o in scl_obs], [True] * 4)
        self.assertEqual([o.usable for o in fm_obs], [True, True, False, True])
        self.assertEqual(fm_obs[2].valid_frac, 0.0)


if __name__ == "__main__":
    unittest.main()
