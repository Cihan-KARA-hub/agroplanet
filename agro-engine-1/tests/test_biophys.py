"""numpy implementation of the ESA biophysical processor: validation against ESA's test cases."""
import os
import unittest

import numpy as np

from agro_engine.optical.biophys import Angles, INPUT_BANDS, coeff_set, compute, load_net

DATA = os.path.join(os.path.dirname(__file__), "data", "biophys")
# The ESA test file gives 5 significant digits: the absolute tolerance is according to the output scale
TOL = {"LAI": 1e-3, "LAI_Cab": 0.15, "FCOVER": 1e-3, "FAPAR": 1e-3}


class TestAgainstEsaTestCases(unittest.TestCase):
    def test_matches_esa_reference_outputs(self):
        for p in ("S2A", "S2B"):
            for v, tol in TOL.items():
                with self.subTest(platform=p, variable=v):
                    t = np.genfromtxt(os.path.join(DATA, f"{p}_{v}.csv"), delimiter=",")
                    t = t[~np.isnan(t).any(axis=1)]
                    net = load_net(v, p)
                    y = np.clip(net.raw(t[:, :11]), net.out_min, net.out_max)   # ESA: clamped to the limit
                    self.assertLess(np.abs(y - t[:, 11]).max(), tol)

    def test_platform_mapping(self):
        self.assertEqual(coeff_set("sentinel-2a"), "S2A")
        self.assertEqual(coeff_set("sentinel-2c"), "S2A")
        self.assertEqual(coeff_set("sentinel-2b"), "S2B")
        self.assertEqual(coeff_set("sentinel-2d"), "S2B")
        self.assertEqual(coeff_set(None), "S2A")


def canopy(soil_frac):
    """Simple mixture: a linear mix of a dense green plant spectrum and a dry soil spectrum (8 bands)."""
    veg = np.array([0.06, 0.03, 0.10, 0.30, 0.40, 0.45, 0.20, 0.09])
    soil = np.array([0.12, 0.16, 0.19, 0.21, 0.23, 0.25, 0.32, 0.28])
    return soil_frac * soil + (1 - soil_frac) * veg


class TestPhysicalConsistency(unittest.TestCase):
    def run_pixels(self, spectra, sun_zenith=35.0):
        n = len(spectra)
        refl = {b: np.array(spectra)[:, k].reshape(1, n) for k, b in enumerate(INPUT_BANDS)}
        ang = Angles(sun_zenith, 150.0, 5.0, 100.0)
        return compute(refl, ang, np.ones((1, n), bool), "sentinel-2a")

    def test_more_vegetation_more_leaf_chlorophyll_water(self):
        bp = self.run_pixels([canopy(f) for f in (0.9, 0.6, 0.3, 0.0)])
        for arr in (bp.lai, bp.ccc, bp.cwc, bp.fcover):
            vals = arr[0]
            self.assertTrue(np.all(np.isfinite(vals)), vals)
            self.assertTrue(np.all(np.diff(vals) > 0), f"bitki arttıkça artmalı: {vals}")
        self.assertTrue(0 < bp.lai[0, -1] < 8)

    def test_leaf_ratios_need_enough_leaves(self):
        bp = self.run_pixels([canopy(0.95), canopy(0.0)])
        cab = bp.leaf_chlorophyll(lai_min=1.0)[0]
        self.assertTrue(np.isnan(cab[0]))              # almost bare: ratio is not computed
        self.assertTrue(10 < cab[1] < 100)             # µg/cm² yaprak: tipik 20–70

    def test_outside_mask_is_nan(self):
        refl = {b: np.full((2, 2), 0.2) for b in INPUT_BANDS}
        mask = np.array([[True, False], [False, False]])
        bp = compute(refl, Angles(35, 150, 5, 100), mask, "sentinel-2a")
        self.assertEqual(int(np.isfinite(bp.lai).sum()) <= 1, True)
        self.assertTrue(np.isnan(bp.lai[1, 1]))


if __name__ == "__main__":
    unittest.main()


class TestAngles(unittest.TestCase):
    XML = """<?xml version="1.0"?>
<n1:Level-2A_Tile_ID xmlns:n1="https://psd-14.sentinel2.eo.esa.int/PSD/S2_PDI_Level-2A_Tile_Metadata.xsd">
 <n1:Geometric_Info><Tile_Angles>
  <Mean_Sun_Angle><ZENITH_ANGLE unit="deg">32.5</ZENITH_ANGLE><AZIMUTH_ANGLE unit="deg">148.2</AZIMUTH_ANGLE></Mean_Sun_Angle>
  <Mean_Viewing_Incidence_Angle_List>
   <Mean_Viewing_Incidence_Angle bandId="0"><ZENITH_ANGLE unit="deg">4.0</ZENITH_ANGLE><AZIMUTH_ANGLE unit="deg">359.0</AZIMUTH_ANGLE></Mean_Viewing_Incidence_Angle>
   <Mean_Viewing_Incidence_Angle bandId="1"><ZENITH_ANGLE unit="deg">6.0</ZENITH_ANGLE><AZIMUTH_ANGLE unit="deg">1.0</AZIMUTH_ANGLE></Mean_Viewing_Incidence_Angle>
  </Mean_Viewing_Incidence_Angle_List>
 </Tile_Angles></n1:Geometric_Info>
</n1:Level-2A_Tile_ID>"""

    def test_granule_metadata(self):
        from agro_engine.optical.angles import parse_granule_metadata
        a = parse_granule_metadata(self.XML)
        self.assertEqual((a.sun_zenith, a.sun_azimuth), (32.5, 148.2))
        self.assertAlmostEqual(a.view_zenith, 5.0)
        self.assertAlmostEqual(min(a.view_azimuth, 360 - a.view_azimuth), 0.0, places=6)  # 359° ile 1°: dairesel ortalama 0°
        self.assertFalse(a.approximate)
        self.assertIsNone(parse_granule_metadata("<bozuk"))

    def test_solar_position_known_values(self):
        from datetime import datetime, timezone
        from agro_engine.optical.angles import solar_position
        z, az = solar_position(datetime(2026, 6, 21, 9, 38, tzinfo=timezone.utc), 40.65, 35.83)
        self.assertAlmostEqual(z, 90 - (90 - 40.65 + 23.44), delta=0.3)   # Amasya, summer solstice noon
        self.assertAlmostEqual(az, 180, delta=2)
