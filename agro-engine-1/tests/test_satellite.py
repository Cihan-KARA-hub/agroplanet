"""End-to-end test of the satellite script: with fake Sentinel-2 GeoTIFFs and STAC records.
Needs no network connection; skipped if the satellite libraries are not installed."""
import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone

HERE = os.path.dirname(__file__)

try:
    import numpy as np
    import pystac
    import rasterio
    from rasterio.transform import from_origin
    from agro_engine.cli import main
    from agro_engine.field.geometry import build_geometry
    from agro_engine.optical import cache, phenology, stac
    from agro_engine.optical.damage import best_scene, damage_stats
    from agro_engine.optical.events import DropKind, detect_drops
    from agro_engine.optical.indices import scene_indices
    from agro_engine.optical.quality import flag_haze
    from agro_engine.optical.scene import load_field_scene
    from agro_engine.optical.series import Observation
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

LAT, LON = 40.761196, 35.478364
EPSG = 32636


def write_band(path, arr, transform, dtype):
    with rasterio.open(path, "w", driver="GTiff", height=arr.shape[0], width=arr.shape[1],
                       count=1, dtype=dtype, crs=f"EPSG:{EPSG}", transform=transform,
                       nodata=0) as dst:
        dst.write(arr.astype(dtype), 1)


@unittest.skipUnless(HAVE, "uydu kütüphaneleri kurulu değil")
class TestSatellitePipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pyproj import Transformer
        cls.tmp = tempfile.mkdtemp()
        x, y = Transformer.from_crs(4326, EPSG, always_xy=True).transform(LON, LAT)
        n = 40  # 400 m x 400 m
        x0, y0 = round(x / 10) * 10 - 200, round(y / 10) * 10 + 200
        cls.transform = from_origin(x0, y0, 10, 10)
        rows, cols = np.mgrid[0:n, 0:n]
        east_half = cols >= n // 2

        def scene(red_refl, nir_refl, swir_refl, scl, offset_dn, re_refl=None):
            def dn(r):
                return np.clip(r * 10000 - offset_dn, 1, 65535)
            re_refl = 0.20 * np.ones_like(red_refl) if re_refl is None else re_refl
            blue = dn(0.03 * np.ones_like(red_refl))
            aot = 120 * np.ones_like(red_refl)  # AOT 0.12: clear weather
            # biophysical bands: green, red edge 2–3, narrow NIR (B8A), SWIR 2
            green = dn(0.06 * np.ones_like(red_refl))
            re2, re3 = dn(0.5 * (re_refl + nir_refl)), dn(0.9 * nir_refl)
            return (blue, dn(red_refl), dn(nir_refl), dn(swir_refl), dn(re_refl), aot, scl,
                    green, re2, re3, dn(nir_refl), dn(0.5 * swir_refl))

        full = np.ones((n, n))
        # healthy: NDVI = (0.40-0.04)/(0.44) ≈ 0.82
        # NDRE: west half (0.40-0.20)/0.60 ≈ 0.33, east half nitrogen-deficient (0.40-0.28)/0.68 ≈ 0.18
        healthy = scene(0.04 * full, 0.40 * full, 0.20 * full, 4 * full, -1000,
                        np.where(east_half, 0.28, 0.20))
        # hail: NDVI ≈ (0.25-0.10)/0.35 ≈ 0.43 in the east half
        red = np.where(east_half, 0.10, 0.04)
        nir = np.where(east_half, 0.25, 0.40)
        hail = scene(red, nir, 0.20 * full, 4 * full, -1000)
        # bulutlu: SCL 9
        cloudy = scene(0.30 * full, 0.32 * full, 0.30 * full, 9 * full, -1000)

        cls.items = []
        for d, sc, pb in ((date(2026, 5, 10), healthy, "05.10"),
                          (date(2026, 5, 25), hail, "05.10"),
                          (date(2026, 5, 30), cloudy, "05.10")):
            assets = {}
            for name, arr, dt in zip(["blue", "red", "nir", "swir16", "rededge1", "aot", "scl",
                                      "green", "rededge2", "rededge3", "nir08", "swir22"], sc,
                                     ["uint16"] * 6 + ["uint8"] + ["uint16"] * 5):
                p = os.path.join(cls.tmp, f"{d}_{name}.tif")
                write_band(p, arr, cls.transform, dt)
                assets[name] = pystac.Asset(
                    href=p, media_type=pystac.MediaType.COG, roles=["data"],
                    extra_fields={"raster:bands": [{"nodata": 0, "data_type": dt}]})
            from pyproj import Transformer as T
            inv = T.from_crs(EPSG, 4326, always_xy=True).transform
            (lx, ly), (ux, uy) = inv(x0, y0 - n * 10), inv(x0 + n * 10, y0)
            item = pystac.Item(
                id=f"S2_{d}", bbox=[lx, ly, ux, uy],
                geometry={"type": "Polygon", "coordinates": [[[lx, ly], [ux, ly], [ux, uy], [lx, uy], [lx, ly]]]},
                datetime=datetime(d.year, d.month, d.day, 8, 30, tzinfo=timezone.utc),
                properties={"s2:processing_baseline": pb, "eo:cloud_cover": 10,
                            "proj:epsg": EPSG, "platform": "sentinel-2a",
                            "view:sun_elevation": 60.0, "view:sun_azimuth": 150.0},
                stac_extensions=["https://stac-extensions.github.io/raster/v1.1.0/schema.json"])
            for k, a in assets.items():
                item.add_asset(k, a)
            cls.items.append(item)

        # tarla: 200 m x 200 m kare, merkez noktada
        fx = (x0 + 100, x0 + 300); fy = (y0 - 300, y0 - 100)
        corners = [inv(fx[0], fy[0]), inv(fx[1], fy[0]), inv(fx[1], fy[1]), inv(fx[0], fy[1])]
        cls.geojson = os.path.join(cls.tmp, "tarla.geojson")
        with open(cls.geojson, "w") as f:
            json.dump({"type": "Feature", "geometry": {"type": "Polygon",
                       "coordinates": [[list(c) for c in corners] + [list(corners[0])]]}}, f)
        stac.search_items = lambda bbox, start, end, max_cloud: cls.items

    def setUp(self):
        self.cwd = os.getcwd()
        os.chdir(self.tmp)

    def tearDown(self):
        os.chdir(self.cwd)

    def test_offset(self):
        self.assertEqual(stac.boa_offset_dn({"s2:processing_baseline": "05.10"}), -1000)
        self.assertEqual(stac.boa_offset_dn({"s2:processing_baseline": "03.01"}), 0)
        self.assertEqual(stac.boa_offset_dn({"s2:processing_baseline": "05.10",
                                           "earthsearch:boa_offset_applied": True}), 0)

    def test_series(self):
        main(["uydu", "seri", "--geojson", self.geojson, "--start", "2026-05-01",
                 "--end", "2026-06-01", "--olay", "2026-05-20", "--out", "seri"])
        import csv
        with open(os.path.join(self.tmp, "seri.csv"), encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([r["tarih"] for r in rows], ["2026-05-10", "2026-05-25", "2026-05-30"])
        self.assertAlmostEqual(float(rows[0]["ndvi"]), 0.818, delta=0.01)
        # median after hail: half 0.82, half 0.43
        self.assertTrue(0.40 < float(rows[1]["ndvi"]) < 0.83)
        self.assertLess(float(rows[1]["ndvi_p10"]), 0.5)
        self.assertEqual(rows[2]["ndvi"], "")  # cloudy date is empty
        # NDVI is flat within the field, NDRE sees the difference in the east half
        self.assertLess(float(rows[0]["ndvi_p90"]) - float(rows[0]["ndvi_p10"]), 0.01)
        self.assertAlmostEqual(float(rows[0]["ndre_p10"]), 0.18, delta=0.02)
        self.assertAlmostEqual(float(rows[0]["ndre_p90"]), 0.33, delta=0.02)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "seri.png")))

        # the module connected to the backtest must be able to read this file
        from agro_engine.fileio import load_ndvi_csv
        obs = load_ndvi_csv(os.path.join(self.tmp, "seri.csv"))
        self.assertEqual(len(obs), 2)

    def test_haze_flag(self):
        def r(d, ndvi, blue, aot):
            return Observation(date.fromisoformat(d), 1.0, ndvi, 0.5, ndvi, ndvi, 0.7, 0.7, 0.7,
                               blue=blue, aot=aot)
        iso = lambda ds: [d.isoformat() for d in ds]
        rows = [r("2026-05-07", 0.95, 0.030, 0.12), r("2026-05-12", 0.88, 0.062, 0.18),
                r("2026-05-17", 0.95, 0.031, 0.11), r("2026-05-27", 0.93, 0.032, 0.45),
                r("2026-06-06", 0.89, 0.033, 0.14)]
        flagged = flag_haze(rows)
        self.assertEqual(iso(flagged), ["2026-05-12", "2026-05-27"])   # blue high / AOT high
        self.assertIsNone(rows[1].ndvi)
        self.assertTrue(rows[1].hazy)
        self.assertEqual(rows[0].ndvi, 0.95)
        rows = [r("2026-05-07", 0.95, 0.03, 0.12)]
        self.assertEqual(flag_haze(rows), [])                 # no day to compare
        # bare soil / drying stubble: blue naturally rises, must not be flagged; snow must be flagged
        rows = [r("2026-07-08", 0.22, 0.060, 0.12), r("2026-07-16", 0.21, 0.065, 0.12),
                r("2026-07-21", 0.16, 0.125, 0.12), r("2026-07-28", 0.13, 0.110, 0.13),
                r("2025-12-20", 0.04, 0.350, 0.10)]
        self.assertEqual(iso(flag_haze(rows)), ["2025-12-20"])

    def test_series_has_haze_columns(self):
        main(["uydu", "seri", "--geojson", self.geojson, "--start", "2026-05-01",
                 "--end", "2026-06-01", "--out", "pus"])
        import csv
        with open(os.path.join(self.tmp, "pus.csv"), encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertAlmostEqual(float(rows[0]["aot"]), 0.12, delta=0.01)
        self.assertAlmostEqual(float(rows[0]["mavi"]), 0.03, delta=0.005)
        self.assertEqual(rows[0]["puslu"], "0")

    def test_pixel_phenology(self):
        from datetime import timedelta
        d0 = date(2026, 1, 1)
        days = [d0 + timedelta(days=k) for k in range(0, 200, 7)]
        def curve(sen_day):
            out = []
            for d in days:
                x = (d - d0).days
                up = 1 / (1 + np.exp(-(x - 60) / 8))
                down = 1 / (1 + np.exp((x - sen_day) / 5))
                out.append(0.1 + 0.85 * up * down)
            return np.array(out)
        t = [d.toordinal() for d in days]
        up, pk, sen = phenology.pixel_phenology(t, curve(160))
        self.assertAlmostEqual(up - d0.toordinal(), 60, delta=3)
        self.assertAlmostEqual(sen - d0.toordinal(), 160, delta=3)
        _, _, sen2 = phenology.pixel_phenology(t, curve(150))
        self.assertAlmostEqual(sen - sen2, 10, delta=3)            # pixel that yellows 10 days early
        y = curve(160); y[20] -= 0.4                               # cloud residue
        _, _, sen3 = phenology.pixel_phenology(t, y)
        self.assertAlmostEqual(sen3, sen, delta=2)
        self.assertTrue(np.isnan(phenology.pixel_phenology(t[:4], y[:4])[2]))  # few observations

    def test_damage(self):
        main(["uydu", "hasar", "--geojson", self.geojson, "--olay", "2026-05-20", "--out", "hasar"])
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "hasar.png")))

    def test_damage_explicit_dates(self):
        main(["uydu", "hasar", "--geojson", self.geojson, "--once", "2026-05-10",
                 "--sonra", "2026-05-25", "--out", "elle"])
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "elle.png")))
        with self.assertRaises(SystemExit):
            main(["uydu", "hasar", "--geojson", self.geojson, "--once", "2026-05-11",
                     "--sonra", "2026-05-25", "--out", "yok"])

    def test_image_series(self):
        main(["uydu", "goruntu", "--geojson", self.geojson, "--start", "2026-05-01",
                 "--end", "2026-06-01", "--out", "gor", "--geotiff"])
        d = os.path.join(self.tmp, "gor")
        files = sorted(os.listdir(d))
        self.assertIn("2026-05-10.png", files)
        self.assertIn("2026-05-25.png", files)
        self.assertNotIn("2026-05-30.png", files)      # cloudy date is skipped
        for f in ("ozet_ndvi.png", "ozet_ndre.png", "animasyon.gif", "liste.csv", "2026-05-10.tif"):
            self.assertIn(f, files)
        with rasterio.open(os.path.join(d, "2026-05-25.tif")) as src:
            nd = src.read(1)
            self.assertEqual(src.count, 3)
            self.assertEqual(src.crs.to_epsg(), EPSG)
        self.assertAlmostEqual(float(np.nanmax(nd)), 0.818, delta=0.02)
        self.assertAlmostEqual(float(np.nanmin(nd)), 0.43, delta=0.03)

    def test_image_series_relative_colors(self):
        main(["uydu", "goruntu", "--geojson", self.geojson, "--start", "2026-05-01",
                 "--end", "2026-06-01", "--out", "gor_g", "--goreli"])
        files = os.listdir(os.path.join(self.tmp, "gor_g"))
        self.assertIn("ozet_ndvi.png", files)
        self.assertIn("2026-05-25.png", files)

    def test_offline_mode(self):
        main(["uydu", "seri", "--geojson", self.geojson, "--start", "2026-05-01",
                 "--end", "2026-06-01", "--out", "on"])
        orig = stac.search_items
        stac.search_items = lambda *a, **k: (_ for _ in ()).throw(AssertionError("ağa çıkılmamalı"))
        try:
            main(["uydu", "seri", "--geojson", self.geojson, "--start", "2026-05-01",
                     "--end", "2026-06-01", "--out", "off", "--cevrimdisi"])
        finally:
            stac.search_items = orig
        self.assertEqual(open(os.path.join(self.tmp, "on.csv")).read(),
                         open(os.path.join(self.tmp, "off.csv")).read())

    def test_auto_damage(self):
        main(["uydu", "hasar", "--geojson", self.geojson, "--start", "2026-05-01",
                 "--end", "2026-06-01", "--out", "oto"])
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "oto.png")))

    def test_detect_classification(self):
        def r(d, v, sp=0.05):
            return Observation(date.fromisoformat(d), 1.0, ndvi=v, ndvi_p10=v - sp / 2,
                               ndvi_p90=v + sp / 2)
        # sudden and patchy drop during the plateau
        ev = detect_drops([r("2026-05-01", 0.80), r("2026-05-06", 0.81),
                              r("2026-05-16", 0.60, 0.30), r("2026-05-21", 0.61, 0.30)])
        self.assertEqual(len(ev), 1)
        self.assertIs(ev[0].kind, DropKind.SUDDEN)
        self.assertTrue(ev[0].patchy)
        # ripening: an already falling curve, continuing at the same rate
        ev = detect_drops([r("2026-06-01", 0.80), r("2026-06-11", 0.68), r("2026-06-21", 0.55)])
        self.assertTrue(all("olgunlaşma" in e.kind.label for e in ev))
        # temporary cloud
        ev = detect_drops([r("2026-05-01", 0.80), r("2026-05-06", 0.60), r("2026-05-11", 0.79)])
        self.assertIs(ev[0].kind, DropKind.TRANSIENT)
        # hasat
        ev = detect_drops([r("2026-07-01", 0.55), r("2026-07-06", 0.20), r("2026-07-11", 0.18)])
        self.assertIs(ev[-1].kind, DropKind.HARVEST)

    def test_cache_second_run_downloads_nothing(self):
        args = ["seri", "--geojson", self.geojson, "--start", "2026-05-01",
                "--end", "2026-06-01", "--out", "c1"]
        main(["uydu"] + args)
        import odc.stac
        orig = odc.stac.load
        odc.stac.load = lambda *a, **k: (_ for _ in ()).throw(AssertionError("indirme yapılmamalı"))
        try:
            main(["uydu"] + args[:-1] + ["c2"])
        finally:
            odc.stac.load = orig
        self.assertEqual(open(os.path.join(self.tmp, "c1.csv")).read(),
                         open(os.path.join(self.tmp, "c2.csv")).read())

    def test_old_cache_without_rededge_is_refreshed(self):
        g = build_geometry(geojson=self.geojson)
        bbox, epsg = g.bbox, g.epsg
        cdir = tempfile.mkdtemp()
        cube = cache.load_cube(self.items, bbox, epsg, cache_dir=cdir)
        _, folder = cache.cache_folder(bbox, epsg, cdir)
        f = os.path.join(folder, "2026-05-10.npz")
        with np.load(f) as z:  # old format: no rededge1
            old = {k: z[k] for k in z.files if k != "rededge1"}
        np.savez_compressed(f, **old)
        self.assertFalse(cache.is_cached(f))
        off = cache.load_cube_offline(bbox, epsg, "2026-05-01", "2026-06-01", cache_dir=cdir)
        self.assertTrue(np.isnan(scene_indices(off.bands(0), 0.0).ndre).all())  # offline: NaN, no crash
        cube = cache.load_cube(self.items, bbox, epsg, cache_dir=cdir)          # online: downloads again
        self.assertTrue(cache.is_cached(f))
        self.assertTrue(scene_indices(cube.bands(0), cube.offset(0)).has_ndre)

    def test_old_cache_gets_only_biophysical_bands(self):
        g = build_geometry(geojson=self.geojson)
        bbox, epsg = g.bbox, g.epsg
        cdir = tempfile.mkdtemp()
        cache.load_cube(self.items, bbox, epsg, cache_dir=cdir)
        _, folder = cache.cache_folder(bbox, epsg, cdir)
        f = os.path.join(folder, "2026-05-10.npz")
        with np.load(f) as z:   # old format: no biophysical bands and angles
            old = {k: z[k] for k in z.files
                   if k not in ("green", "rededge2", "rededge3", "nir08", "swir22", "sun_zenith")}
            red_before = z["red"].copy()
        np.savez_compressed(f, **old)
        self.assertEqual(sorted(cache.missing_bands(f)), ["green", "nir08", "rededge2", "rededge3", "swir22"])
        import odc.stac
        seen = []
        orig = odc.stac.load
        odc.stac.load = lambda items, bands, **kw: (seen.append(sorted(bands)), orig(items, bands=bands, **kw))[1]
        try:
            cube = cache.load_cube(self.items, bbox, epsg, cache_dir=cdir)
        finally:
            odc.stac.load = orig
        self.assertEqual(seen, [["green", "nir08", "rededge2", "rededge3", "swir22"]])   # only the missing ones
        self.assertTrue(cache.is_cached(f))
        with np.load(f) as z:
            np.testing.assert_array_equal(z["red"], red_before)                       # eski bantlar korunur
        m = cube.meta[date(2026, 5, 10)]
        self.assertEqual(m.platform, "sentinel-2a")
        self.assertAlmostEqual(m.angles.sun_zenith, 30.0)                                # STAC: 90 - 60
        self.assertTrue(m.angles.approximate)                                             # viewing angle approximate

    def test_field_drawn_as_two_lines(self):
        g = build_geometry(geojson=os.path.join(HERE, "tarla_iki_parca.geojson"))
        self.assertEqual(g.wgs.geom_type, "Polygon")
        self.assertAlmostEqual(g.utm.area, 29860, delta=500)

    def test_network_failure_retry_and_resume(self):
        import time as _t
        import odc.stac
        orig_load, orig_sleep = odc.stac.load, _t.sleep
        _t.sleep = lambda *_: None
        g = build_geometry(geojson=self.geojson)
        bbox, epsg = g.bbox, g.epsg
        cdir = tempfile.mkdtemp()
        calls = {"n": 0}

        def flaky(*a, **k):  # the first call gives a network error, then recovers
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("Read failed")
            return orig_load(*a, **k)
        try:
            odc.stac.load = flaky
            cube = cache.load_cube(self.items, bbox, epsg, cache_dir=cdir)
            self.assertEqual(len(cube.days), 3)          # the retry saved it

            cache2 = tempfile.mkdtemp()
            odc.stac.load = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("Read failed"))
            cube = cache.load_cube(self.items, bbox, epsg, cache_dir=cache2)
            self.assertEqual(len(cube.days), 0)          # did not crash, nothing was recorded
            odc.stac.load = orig_load
            cube = cache.load_cube(self.items, bbox, epsg, cache_dir=cache2)
            self.assertEqual(len(cube.days), 3)          # the next run completed it
        finally:
            odc.stac.load, _t.sleep = orig_load, orig_sleep

    def test_offset_sanity_check(self):
        rng = np.random.default_rng(0)
        scl = np.full((20, 20), 4)
        harmonized = {"red": rng.integers(50, 900, (20, 20)), "scl": scl}
        raw = {"red": rng.integers(1050, 1900, (20, 20)), "scl": scl}
        self.assertEqual(cache.check_offset(harmonized, -1000.0), 0.0)   # the flag is wrong, fix it
        self.assertEqual(cache.check_offset(raw, -1000.0), -1000.0)      # truly raw data
        self.assertEqual(cache.check_offset(harmonized, 0.0), 0.0)

    def test_damage_stats(self):
        g = build_geometry(geojson=self.geojson)
        self.assertEqual(g.epsg, EPSG)
        sc = load_field_scene(g, "2026-05-01", "2026-06-01", max_cloud=80)
        b = best_scene(sc.cube, sc.mask, date(2026, 5, 20), False, 20, 0.6)
        a = best_scene(sc.cube, sc.mask, date(2026, 5, 20), True, 20, 0.6)
        self.assertEqual(b.day, date(2026, 5, 10))
        self.assertEqual(a.day, date(2026, 5, 25))  # the cloudy 30 May is not selected
        st = damage_stats(b.ndvi, a.ndvi, sc.mask & b.valid & a.valid)
        self.assertAlmostEqual(st.frac_drop_020, 0.5, delta=0.1)


if __name__ == "__main__":
    unittest.main()
