"""Uydu betiği uçtan uca testi: sahte Sentinel-2 GeoTIFF'leri ve STAC kayıtlarıyla.
Ağ bağlantısı gerektirmez; uydu kütüphaneleri kurulu değilse atlanır."""
import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "satellite"))

try:
    import numpy as np
    import pystac
    import rasterio
    from rasterio.transform import from_origin
    import tarla_uydu as tu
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
            aot = 120 * np.ones_like(red_refl)  # AOT 0.12: açık hava
            return blue, dn(red_refl), dn(nir_refl), dn(swir_refl), dn(re_refl), aot, scl

        full = np.ones((n, n))
        # sağlıklı: NDVI = (0.40-0.04)/(0.44) ≈ 0.82
        # NDRE: batı yarısı (0.40-0.20)/0.60 ≈ 0.33, doğu yarısı azot eksik (0.40-0.28)/0.68 ≈ 0.18
        healthy = scene(0.04 * full, 0.40 * full, 0.20 * full, 4 * full, -1000,
                        np.where(east_half, 0.28, 0.20))
        # dolu: doğu yarısında NDVI ≈ (0.25-0.10)/0.35 ≈ 0.43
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
            for name, arr, dt in zip(["blue", "red", "nir", "swir16", "rededge1", "aot", "scl"], sc,
                                     ["uint16"] * 6 + ["uint8"]):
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
                            "proj:epsg": EPSG},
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
        tu.search_items = lambda bbox, start, end, max_cloud: cls.items

    def setUp(self):
        self.cwd = os.getcwd()
        os.chdir(self.tmp)

    def tearDown(self):
        os.chdir(self.cwd)

    def test_offset(self):
        self.assertEqual(tu.boa_offset_dn({"s2:processing_baseline": "05.10"}), -1000)
        self.assertEqual(tu.boa_offset_dn({"s2:processing_baseline": "03.01"}), 0)
        self.assertEqual(tu.boa_offset_dn({"s2:processing_baseline": "05.10",
                                           "earthsearch:boa_offset_applied": True}), 0)

    def test_series(self):
        tu.main(["seri", "--geojson", self.geojson, "--start", "2026-05-01",
                 "--end", "2026-06-01", "--olay", "2026-05-20", "--out", "seri"])
        import csv
        rows = list(csv.DictReader(open(os.path.join(self.tmp, "seri.csv"))))
        self.assertEqual([r["tarih"] for r in rows], ["2026-05-10", "2026-05-25", "2026-05-30"])
        self.assertAlmostEqual(float(rows[0]["ndvi"]), 0.818, delta=0.01)
        # dolu sonrası medyan: yarısı 0.82, yarısı 0.43
        self.assertTrue(0.40 < float(rows[1]["ndvi"]) < 0.83)
        self.assertLess(float(rows[1]["ndvi_p10"]), 0.5)
        self.assertEqual(rows[2]["ndvi"], "")  # bulutlu tarih boş
        # NDVI tarla içinde düz, NDRE doğu yarısındaki farkı görüyor
        self.assertLess(float(rows[0]["ndvi_p90"]) - float(rows[0]["ndvi_p10"]), 0.01)
        self.assertAlmostEqual(float(rows[0]["ndre_p10"]), 0.18, delta=0.02)
        self.assertAlmostEqual(float(rows[0]["ndre_p90"]), 0.33, delta=0.02)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "seri.png")))

        # backtest'e bağlanan modül bu dosyayı okuyabilmeli
        sys.path.insert(0, os.path.join(HERE, ".."))
        from agro_engine.ndvi_kc import load_ndvi_csv
        obs = load_ndvi_csv(os.path.join(self.tmp, "seri.csv"))
        self.assertEqual(len(obs), 2)

    def test_haze_flag(self):
        def r(d, ndvi, blue, aot):
            return {"tarih": d, "ndvi": ndvi, "ndmi": 0.5, "ndvi_p10": ndvi, "ndvi_p90": ndvi,
                    "ndre": 0.7, "ndre_p10": 0.7, "ndre_p90": 0.7, "mavi": blue, "aot": aot,
                    "puslu": 0, "not": ""}
        rows = [r("2026-05-07", 0.95, 0.030, 0.12), r("2026-05-12", 0.88, 0.062, 0.18),
                r("2026-05-17", 0.95, 0.031, 0.11), r("2026-05-27", 0.93, 0.032, 0.45),
                r("2026-06-06", 0.89, 0.033, 0.14)]
        flagged = tu.flag_haze(rows)
        self.assertEqual(flagged, ["2026-05-12", "2026-05-27"])   # mavi yüksek / AOT yüksek
        self.assertEqual(rows[1]["ndvi"], "")
        self.assertEqual(rows[0]["ndvi"], 0.95)
        rows = [r("2026-05-07", 0.95, 0.03, 0.12)]
        self.assertEqual(tu.flag_haze(rows), [])                 # karşılaştıracak gün yok
        # çıplak toprak / kuruyan anız: mavi doğal artar, işaretlenmemeli; kar işaretlenmeli
        rows = [r("2026-07-08", 0.22, 0.060, 0.12), r("2026-07-16", 0.21, 0.065, 0.12),
                r("2026-07-21", 0.16, 0.125, 0.12), r("2026-07-28", 0.13, 0.110, 0.13),
                r("2025-12-20", 0.04, 0.350, 0.10)]
        self.assertEqual(tu.flag_haze(rows), ["2025-12-20"])

    def test_series_has_haze_columns(self):
        tu.main(["seri", "--geojson", self.geojson, "--start", "2026-05-01",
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
        up, pk, sen = tu.pixel_phenology(t, curve(160))
        self.assertAlmostEqual(up - d0.toordinal(), 60, delta=3)
        self.assertAlmostEqual(sen - d0.toordinal(), 160, delta=3)
        _, _, sen2 = tu.pixel_phenology(t, curve(150))
        self.assertAlmostEqual(sen - sen2, 10, delta=3)            # 10 gün erken sararan piksel
        y = curve(160); y[20] -= 0.4                               # bulut kalıntısı
        _, _, sen3 = tu.pixel_phenology(t, y)
        self.assertAlmostEqual(sen3, sen, delta=2)
        self.assertTrue(np.isnan(tu.pixel_phenology(t[:4], y[:4])[2]))  # az gözlem

    def test_damage(self):
        tu.main(["hasar", "--geojson", self.geojson, "--olay", "2026-05-20", "--out", "hasar"])
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "hasar.png")))

    def test_damage_explicit_dates(self):
        tu.main(["hasar", "--geojson", self.geojson, "--once", "2026-05-10",
                 "--sonra", "2026-05-25", "--out", "elle"])
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "elle.png")))
        with self.assertRaises(SystemExit):
            tu.main(["hasar", "--geojson", self.geojson, "--once", "2026-05-11",
                     "--sonra", "2026-05-25", "--out", "yok"])

    def test_image_series(self):
        tu.main(["goruntu", "--geojson", self.geojson, "--start", "2026-05-01",
                 "--end", "2026-06-01", "--out", "gor", "--geotiff"])
        d = os.path.join(self.tmp, "gor")
        files = sorted(os.listdir(d))
        self.assertIn("2026-05-10.png", files)
        self.assertIn("2026-05-25.png", files)
        self.assertNotIn("2026-05-30.png", files)      # bulutlu tarih atlanır
        for f in ("ozet_ndvi.png", "ozet_ndre.png", "animasyon.gif", "liste.csv", "2026-05-10.tif"):
            self.assertIn(f, files)
        with rasterio.open(os.path.join(d, "2026-05-25.tif")) as src:
            nd = src.read(1)
            self.assertEqual(src.count, 3)
            self.assertEqual(src.crs.to_epsg(), EPSG)
        self.assertAlmostEqual(float(np.nanmax(nd)), 0.818, delta=0.02)
        self.assertAlmostEqual(float(np.nanmin(nd)), 0.43, delta=0.03)

    def test_image_series_relative_colors(self):
        tu.main(["goruntu", "--geojson", self.geojson, "--start", "2026-05-01",
                 "--end", "2026-06-01", "--out", "gor_g", "--goreli"])
        files = os.listdir(os.path.join(self.tmp, "gor_g"))
        self.assertIn("ozet_ndvi.png", files)
        self.assertIn("2026-05-25.png", files)

    def test_offline_mode(self):
        tu.main(["seri", "--geojson", self.geojson, "--start", "2026-05-01",
                 "--end", "2026-06-01", "--out", "on"])
        orig = tu.search_items
        tu.search_items = lambda *a, **k: (_ for _ in ()).throw(AssertionError("ağa çıkılmamalı"))
        try:
            tu.main(["seri", "--geojson", self.geojson, "--start", "2026-05-01",
                     "--end", "2026-06-01", "--out", "off", "--cevrimdisi"])
        finally:
            tu.search_items = orig
        self.assertEqual(open(os.path.join(self.tmp, "on.csv")).read(),
                         open(os.path.join(self.tmp, "off.csv")).read())

    def test_auto_damage(self):
        tu.main(["hasar", "--geojson", self.geojson, "--start", "2026-05-01",
                 "--end", "2026-06-01", "--out", "oto"])
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "oto.png")))

    def test_detect_classification(self):
        def r(d, v, sp=0.05):
            return {"tarih": d, "ndvi": v, "ndvi_p10": v - sp / 2, "ndvi_p90": v + sp / 2}
        # plato sırasında ani ve lekeli düşüş
        ev = tu.detect_drops([r("2026-05-01", 0.80), r("2026-05-06", 0.81),
                              r("2026-05-16", 0.60, 0.30), r("2026-05-21", 0.61, 0.30)])
        self.assertEqual(len(ev), 1)
        self.assertTrue(ev[0]["tur"].startswith("ani"))
        self.assertTrue(ev[0]["lekeli"])
        # olgunlaşma: zaten düşen eğri, aynı hızda devam
        ev = tu.detect_drops([r("2026-06-01", 0.80), r("2026-06-11", 0.68), r("2026-06-21", 0.55)])
        self.assertTrue(all("olgunlaşma" in e["tur"] for e in ev))
        # geçici bulut
        ev = tu.detect_drops([r("2026-05-01", 0.80), r("2026-05-06", 0.60), r("2026-05-11", 0.79)])
        self.assertTrue(ev[0]["tur"].startswith("geçici"))
        # hasat
        ev = tu.detect_drops([r("2026-07-01", 0.55), r("2026-07-06", 0.20), r("2026-07-11", 0.18)])
        self.assertTrue(ev[-1]["tur"].startswith("hasat"))

    def test_cache_second_run_downloads_nothing(self):
        args = ["seri", "--geojson", self.geojson, "--start", "2026-05-01",
                "--end", "2026-06-01", "--out", "c1"]
        tu.main(args)
        import odc.stac
        orig = odc.stac.load
        odc.stac.load = lambda *a, **k: (_ for _ in ()).throw(AssertionError("indirme yapılmamalı"))
        try:
            tu.main(args[:-1] + ["c2"])
        finally:
            odc.stac.load = orig
        self.assertEqual(open(os.path.join(self.tmp, "c1.csv")).read(),
                         open(os.path.join(self.tmp, "c2.csv")).read())

    def test_old_cache_without_rededge_is_refreshed(self):
        geom, epsg = tu.build_geometry(geojson=self.geojson)
        b = geom.bounds
        bbox = [b[0] - 5e-4, b[1] - 5e-4, b[2] + 5e-4, b[3] + 5e-4]
        cache = tempfile.mkdtemp()
        cube = tu.load_cube(self.items, bbox, epsg, cache_dir=cache)
        _, folder = tu.cache_folder(bbox, epsg, cache)
        f = os.path.join(folder, "2026-05-10.npz")
        with np.load(f) as z:  # eski biçim: rededge1 yok
            old = {k: z[k] for k in z.files if k != "rededge1"}
        np.savez_compressed(f, **old)
        self.assertFalse(tu._cached(f))
        off = tu.load_cube_offline(bbox, epsg, "2026-05-01", "2026-06-01", cache_dir=cache)
        self.assertTrue(np.isnan(tu.ndre_for_time(off, 0, 0.0)).all())   # çevrimdışı: NaN, çökme yok
        cube = tu.load_cube(self.items, bbox, epsg, cache_dir=cache)     # çevrimiçi: yeniden indirir
        self.assertTrue(tu._cached(f))
        self.assertTrue(np.isfinite(tu.ndre_for_time(cube, 0, cube.offsets[cube.days[0]])).any())

    def test_field_drawn_as_two_lines(self):
        g, epsg = tu.build_geometry(geojson=os.path.join(HERE, "tarla_iki_parca.geojson"))
        self.assertEqual(g.geom_type, "Polygon")
        self.assertAlmostEqual(tu.to_utm(g, epsg).area, 29860, delta=500)

    def test_network_failure_retry_and_resume(self):
        import time as _t
        import odc.stac
        orig_load, orig_sleep = odc.stac.load, _t.sleep
        _t.sleep = lambda *_: None
        geom, epsg = tu.build_geometry(geojson=self.geojson)
        b = geom.bounds
        bbox = [b[0] - 5e-4, b[1] - 5e-4, b[2] + 5e-4, b[3] + 5e-4]
        cache = tempfile.mkdtemp()
        calls = {"n": 0}

        def flaky(*a, **k):  # ilk çağrı ağ hatası verir, sonra düzelir
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("Read failed")
            return orig_load(*a, **k)
        try:
            odc.stac.load = flaky
            cube = tu.load_cube(self.items, bbox, epsg, cache_dir=cache)
            self.assertEqual(len(cube.days), 3)          # yeniden deneme kurtardı

            cache2 = tempfile.mkdtemp()
            odc.stac.load = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("Read failed"))
            cube = tu.load_cube(self.items, bbox, epsg, cache_dir=cache2)
            self.assertEqual(len(cube.days), 0)          # çökmedi, hiçbir şey kaydedilmedi
            odc.stac.load = orig_load
            cube = tu.load_cube(self.items, bbox, epsg, cache_dir=cache2)
            self.assertEqual(len(cube.days), 3)          # sonraki çalıştırma tamamladı
        finally:
            odc.stac.load, _t.sleep = orig_load, orig_sleep

    def test_offset_sanity_check(self):
        rng = np.random.default_rng(0)
        scl = np.full((20, 20), 4)
        harmonized = {"red": rng.integers(50, 900, (20, 20)), "scl": scl}
        raw = {"red": rng.integers(1050, 1900, (20, 20)), "scl": scl}
        self.assertEqual(tu.check_offset(harmonized, -1000.0), 0.0)   # işaret yanlış, düzelt
        self.assertEqual(tu.check_offset(raw, -1000.0), -1000.0)      # gerçekten ham veri
        self.assertEqual(tu.check_offset(harmonized, 0.0), 0.0)

    def test_damage_stats(self):
        geom, epsg = tu.build_geometry(geojson=self.geojson)
        self.assertEqual(epsg, EPSG)
        ds, mask, offs = tu.prepare(type("A", (), {"lat": None, "lon": None, "radius": 30,
                                                   "geojson": self.geojson, "inset": 10,
                                                   "max_cloud": 80, "min_drop": 0.1})(), "2026-05-01", "2026-06-01")
        b = tu.best_scene(ds, mask, offs, date(2026, 5, 20), False, 20, 0.6)
        a = tu.best_scene(ds, mask, offs, date(2026, 5, 20), True, 20, 0.6)
        self.assertEqual(b[0], date(2026, 5, 10))
        self.assertEqual(a[0], date(2026, 5, 25))  # bulutlu 30 Mayıs seçilmez
        st = tu.damage_stats(b[2], a[2], mask & b[3] & a[3])
        self.assertAlmostEqual(st["dusus_020_oran"], 0.5, delta=0.1)


if __name__ == "__main__":
    unittest.main()
