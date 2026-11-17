"""Radar script test: with fake Sentinel-1 RTC files, no network needed."""
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(__file__)

try:
    import numpy as np
    import pystac
    import rasterio
    from rasterio.transform import from_origin
    from agro_engine.cli import main
    from agro_engine.cli import radar as radar_cli
    from agro_engine.radar import stac as radar_stac
    from agro_engine.radar.series import RadarObservation, add_anomalies
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

LAT, LON, EPSG = 40.7639, 35.4822, 32636


@unittest.skipUnless(HAVE, "uydu kütüphaneleri kurulu değil")
class TestRadar(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pyproj import Transformer
        import json
        cls.tmp = tempfile.mkdtemp()
        x, y = Transformer.from_crs(4326, EPSG, always_xy=True).transform(LON, LAT)
        n = 40
        x0, y0 = round(x / 10) * 10 - 200, round(y / 10) * 10 + 200
        tf = from_origin(x0, y0, 10, 10)
        inv = Transformer.from_crs(EPSG, 4326, always_xy=True).transform
        rng = np.random.default_rng(1)
        cls.wet_days = {date(2026, 6, 12), date(2026, 7, 6)}   # 12 June rain, 6 July irrigation (pass days)
        cls.items = []
        d0 = date(2026, 5, 1)
        for k in range(0, 100, 3):
            d = d0 + timedelta(days=k)
            orbit, base = (("des", 7), -13.0) if (k // 3) % 2 == 0 else (("asc", 160), -11.0)
            db = base + (3.0 if d in cls.wet_days else 0.0)
            # speckle noise: exponentially distributed power
            vv = (10 ** (db / 10)) * rng.exponential(1.0, (n, n))
            vh = (10 ** ((db - 7) / 10)) * rng.exponential(1.0, (n, n))
            assets = {}
            for name, arr in (("vv", vv), ("vh", vh)):
                p = os.path.join(cls.tmp, f"{d}_{name}.tif")
                with rasterio.open(p, "w", driver="GTiff", height=n, width=n, count=1, dtype="float32",
                                   crs=f"EPSG:{EPSG}", transform=tf, nodata=np.nan) as dst:
                    dst.write(arr.astype("float32"), 1)
                assets[name] = pystac.Asset(href=p, media_type=pystac.MediaType.COG, roles=["data"],
                                            extra_fields={"raster:bands": [{"data_type": "float32"}]})
            (lx, ly), (ux, uy) = inv(x0, y0 - n * 10), inv(x0 + n * 10, y0)
            it = pystac.Item(id=f"S1_{d}", bbox=[lx, ly, ux, uy],
                             geometry={"type": "Polygon", "coordinates": [[[lx, ly], [ux, ly], [ux, uy], [lx, uy], [lx, ly]]]},
                             datetime=datetime(d.year, d.month, d.day, 3, 50, tzinfo=timezone.utc),
                             properties={"sat:orbit_state": "descending" if orbit[0] == "des" else "ascending",
                                         "sat:relative_orbit": orbit[1], "proj:epsg": EPSG},
                             stac_extensions=["https://stac-extensions.github.io/raster/v1.1.0/schema.json"])
            for kk, a in assets.items():
                it.add_asset(kk, a)
            cls.items.append(it)
        fx, fy = (x0 + 100, x0 + 300), (y0 - 300, y0 - 100)
        corners = [inv(fx[0], fy[0]), inv(fx[1], fy[0]), inv(fx[1], fy[1]), inv(fx[0], fy[1])]
        cls.geojson = os.path.join(cls.tmp, "t.geojson")
        json.dump({"type": "Feature", "geometry": {"type": "Polygon",
                   "coordinates": [[list(c) for c in corners] + [list(corners[0])]]}}, open(cls.geojson, "w"))
        radar_stac.search_items = lambda bbox, s, e: cls.items
        def load_rain(lat, lon, s, e):   # every day like Open-Meteo; only 11-12 June had rain
            days = {s + timedelta(days=i): 0.0 for i in range((e - s).days + 1)}
            days.update({date(2026, 6, 11): 18.0, date(2026, 6, 12): 6.0})
            return days
        radar_cli.load_rain = load_rain

    def setUp(self):
        self.cwd = os.getcwd(); os.chdir(self.tmp)

    def tearDown(self):
        os.chdir(self.cwd)

    def test_detects_rain_and_irrigation(self):
        import csv, io, contextlib
        with open("sul.csv", "w") as f:
            f.write("tarih,mm\n2026-07-06,60\n2026-07-20,60\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            main(["radar", "--geojson", self.geojson, "--start", "2026-05-01", "--end", "2026-08-10",
                  "--sulamalar", "sul.csv", "--out", "r"])
        out = buf.getvalue()
        self.assertIn("2026-06-12", out)
        self.assertIn("yağmur", out)
        self.assertIn("2026-07-06  des7", out)
        self.assertIn("→ sulama,", out)            # 6 July recorded irrigation: not a "candidate"
        self.assertIn("2026-07-06: görüldü", out)
        self.assertIn("2026-07-20: görülmedi", out)   # no wetting that day (wrong record)
        with open("r.csv", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len({r["yorunge"] for r in rows}), 2)
        events = out.split("Islanma olayları")[1].split("Bilinen")[0]
        self.assertEqual(events.count(" dB  → "), 2)   # only two real wettings, no false alarm
        self.assertTrue(os.path.exists("r.png"))

    def test_orbit_offset_removed(self):
        t0 = datetime(2026, 5, 1)
        rows = add_anomalies([
            RadarObservation(t0 + timedelta(days=i), "asc" if i % 2 else "des",
                             -11 if i % 2 else -13, -18, -6, 100) for i in range(20)])
        self.assertTrue(all(abs(r.vv_anomaly) < 1e-9 for r in rows))

    def test_offline(self):
        main(["radar", "--geojson", self.geojson, "--start", "2026-05-01", "--end", "2026-08-10",
              "--yagissiz", "--out", "on"])
        orig = radar_stac.search_items
        radar_stac.search_items = lambda *a: (_ for _ in ()).throw(AssertionError("ağa çıkılmamalı"))
        try:
            main(["radar", "--geojson", self.geojson, "--start", "2026-05-01", "--end", "2026-08-10",
                  "--yagissiz", "--cevrimdisi", "--out", "off"])
        finally:
            radar_stac.search_items = orig
        self.assertEqual(open("on.csv").read(), open("off.csv").read())


if __name__ == "__main__":
    unittest.main()
