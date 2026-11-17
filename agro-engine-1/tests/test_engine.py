import unittest
from datetime import date, timedelta

from agro_engine.core.crops import CROPS, kc_on_day, kcb_on_day, root_depth_on_day
from agro_engine.core.et0 import et0_penman_monteith, rs_from_sunshine, wind_at_2m
from agro_engine.core.recommend import amount_on, recommend
from agro_engine.core.soils import SOILS
from agro_engine.core.water_balance import DayInput, Field, WaterBalance


class TestET0(unittest.TestCase):
    def test_fao56_example_18(self):
        """FAO-56 Example 18: Brussels, 6 July → ET0 = 3.9 mm/day."""
        lat = 50 + 48 / 60
        doy = 187
        rs = rs_from_sunshine(9.25, lat, doy)
        self.assertAlmostEqual(rs, 22.07, delta=0.1)
        u2 = wind_at_2m(10 / 3.6, 10)
        self.assertAlmostEqual(u2, 2.078, delta=0.01)
        et0 = et0_penman_monteith(tmax=21.5, tmin=12.3, rs=rs, u2=u2, lat_deg=lat,
                                  elevation_m=100, doy=doy, rh_max=84, rh_min=63)
        self.assertAlmostEqual(et0, 3.9, delta=0.1)


class TestCrop(unittest.TestCase):
    def test_sunflower_kc_curve(self):
        c = CROPS["aycicegi"]
        self.assertEqual(kc_on_day(c, 0), c.kc_ini)
        self.assertEqual(kc_on_day(c, 24), c.kc_ini)
        mid_dev = c.l_ini + c.l_dev // 2
        self.assertTrue(c.kc_ini < kc_on_day(c, mid_dev) < c.kc_mid)
        self.assertEqual(kc_on_day(c, c.l_ini + c.l_dev + 1), c.kc_mid)
        self.assertAlmostEqual(kc_on_day(c, c.season_length - 1), c.kc_end, delta=0.05)
        self.assertEqual(kc_on_day(c, c.season_length), 0.0)
        self.assertEqual(kc_on_day(c, -1), 0.0)

    def test_root_growth(self):
        c = CROPS["aycicegi"]
        self.assertEqual(root_depth_on_day(c, 0), c.zr_min)
        self.assertEqual(root_depth_on_day(c, 200), c.zr_max)


def season(planting, n, et0=6.0, rain=None):
    rain = rain or {}
    return [DayInput(planting + timedelta(days=i), et0, rain.get(i, 0.0)) for i in range(n)]


class TestWaterBalance(unittest.TestCase):
    def setUp(self):
        self.planting = date(2026, 4, 20)
        self.field = Field(CROPS["aycicegi"], SOILS["tin"], self.planting)

    def test_mass_balance(self):
        """Total water in - out = change in depletion."""
        days = season(self.planting, 90, rain={10: 25, 40: 8, 41: 1})
        days[50].irrigation = 40
        wb = WaterBalance(self.field)
        hist = wb.run(days)
        water_in = sum(s.p_eff + s.irrigation for s in hist)
        water_out = sum(s.etc_adj + s.dp for s in hist)
        # since Dr does not change with root growth, the start is from 0:
        self.assertAlmostEqual(hist[-1].dr, water_out - water_in, delta=1e-6)

    def test_rain_enters_and_wets_surface(self):
        """In the dual coefficient method rain enters as it is; surface wetness determines evaporation."""
        wb = WaterBalance(self.field)
        wb.run(season(self.planting, 15))                     # let the surface be dry
        dry = wb.history[-1]
        wet = wb.step(DayInput(dry.day + timedelta(days=1), 6.0, precip=20.0))
        self.assertEqual(wet.p_eff, 20.0)
        self.assertGreater(wet.ke, 2 * dry.ke)

    def test_stress_reduces_et(self):
        hist = WaterBalance(self.field).run(season(self.planting, 100, et0=7.0))
        stressed = [s for s in hist if s.ks < 1]
        self.assertTrue(stressed, "kuru sezonda stres bekleniyordu")
        self.assertTrue(all(s.etc_adj < s.etc for s in stressed))
        self.assertTrue(all(0 <= s.dr <= s.taw for s in hist))


class TestRecommend(unittest.TestCase):
    def setUp(self):
        self.planting = date(2026, 4, 20)
        self.field = Field(CROPS["aycicegi"], SOILS["tin"], self.planting)

    def test_wait_then_irrigate(self):
        wb = WaterBalance(self.field)
        wb.run(season(self.planting, 60, rain={i: 15 for i in range(0, 60, 2)}))
        today = wb.history[-1].day
        self.assertFalse(wb.history[-1].needs_water)
        fc = [DayInput(today + timedelta(days=i + 1), 7.0) for i in range(10)]
        r = recommend(wb, fc, "damla")
        self.assertEqual(r.action, "sula")
        self.assertGreater(r.day, today)
        self.assertAlmostEqual(r.gross_mm, r.net_mm / 0.9, delta=1e-6)
        # the recommendation must not change the state
        self.assertEqual(wb.history[-1].day, today)

    def test_no_irrigation_when_wet(self):
        wb = WaterBalance(self.field)
        wb.run(season(self.planting, 60, rain={58: 80, 59: 80}))
        today = wb.history[-1].day
        fc = [DayInput(today + timedelta(days=i + 1), 2.0, 5.0) for i in range(3)]
        self.assertEqual(recommend(wb, fc).action, "bekle")

    def test_rotation_amount(self):
        wb = WaterBalance(self.field)
        wb.run(season(self.planting, 60, rain={58: 80, 59: 80}))
        today = wb.history[-1].day
        fc = [DayInput(today + timedelta(days=i + 1), 6.0) for i in range(5)]
        net, gross = amount_on(wb, fc, today + timedelta(days=3), "salma")
        self.assertGreater(net, 0)
        self.assertAlmostEqual(gross, net / 0.6, delta=1e-6)


class TestAllCrops(unittest.TestCase):
    def test_params_sane(self):
        for key, c in CROPS.items():
            with self.subTest(crop=key):
                self.assertGreater(c.season_length, 60)
                self.assertTrue(0 < c.kc_ini <= c.kc_mid)
                self.assertTrue(0.1 <= c.p <= 0.8)
                self.assertTrue(c.zr_min < c.zr_max)
                self.assertTrue(c.l_ini + c.l_dev + c.l_mid <= c.irrigation_cutoff_dap
                                < c.season_length)
                kcs = [kc_on_day(c, d) for d in range(c.season_length)]
                self.assertTrue(all(0 < k <= max(c.kc_mid, c.kc_ini) + 1e-9 for k in kcs))
                # Kcb (Table 17): transpiration is smaller than the single coefficient, 0.15 on bare soil
                self.assertEqual(c.kcb_ini, 0.15)
                self.assertTrue(c.kcb_ini < c.kcb_mid <= c.kc_mid)
                kcbs = [kcb_on_day(c, d) for d in range(c.season_length)]
                self.assertTrue(all(0 < k <= c.kcb_mid + 1e-9 for k in kcbs))

    def test_winter_wheat_season_runs(self):
        f = Field(CROPS["bugday"], SOILS["siltli_tin"], date(2025, 10, 25))
        hist = WaterBalance(f).run(season(f.planting, CROPS["bugday"].season_length,
                                          et0=2.5, rain={i: 6 for i in range(0, 240, 5)}))
        self.assertEqual(len(hist), 240)
        self.assertTrue(all(0 <= s.dr <= s.taw for s in hist))

    def test_custom_stages(self):
        c = CROPS["arpa"].with_stages(20, 120, 30, 20)
        self.assertEqual(c.season_length, 190)


class TestForecastAndCutoff(unittest.TestCase):
    def setUp(self):
        from agro_engine.analysis.backtest import simulate
        self.simulate = simulate
        self.planting = date(2026, 4, 20)
        self.field = Field(CROPS["aycicegi"], SOILS["tin"], self.planting)

    def weather(self, rain_day, n=110):
        return [(self.planting + timedelta(days=i), 6.0, 60.0 if i == rain_day else 0.0)
                for i in range(n)]

    def first_irrigation(self, res):
        return next(s.dap for s in res.history if s.irrigation > 0)

    def test_postpone_before_rain(self):
        no_fc = self.simulate(self.field, self.weather(999), None, auto=True, forecast="yok")
        first = self.first_irrigation(no_fc)
        # same season, but 60 mm of rain falls the day after the day the model would irrigate
        wx = self.weather(first + 1)
        blind = self.simulate(self.field, wx, None, auto=True, forecast="yok")
        seeing = self.simulate(self.field, wx, None, auto=True, forecast="mukemmel")
        self.assertEqual(self.first_irrigation(blind), first)
        self.assertNotEqual(self.first_irrigation(seeing), first)
        self.assertTrue(seeing.postponed)
        self.assertLess(sum(s.irrigation for s in seeing.history),
                        sum(s.irrigation for s in blind.history))

    def test_no_irrigation_after_cutoff(self):
        res = self.simulate(self.field, self.weather(999, n=120), None, auto=True)
        cutoff = CROPS["aycicegi"].irrigation_cutoff_dap
        self.assertTrue(all(s.irrigation == 0 for s in res.history if s.dap > cutoff))
        self.assertIsNotNone(res.cutoff_day)

    def test_recommend_waits_for_rain(self):
        wb = WaterBalance(self.field)
        wb.run(season(self.planting, 75, et0=7.0))
        self.assertTrue(wb.history[-1].needs_water)
        today = wb.history[-1].day
        dry = [DayInput(today + timedelta(days=1), 6.0, 0.0)]
        wet = [DayInput(today + timedelta(days=1), 3.0, 80.0)]
        self.assertEqual(recommend(wb, dry).action, "sula")
        self.assertEqual(recommend(wb, wet).action, "bekle")


class TestNdviKc(unittest.TestCase):
    def setUp(self):
        from agro_engine.analysis import ndvi_kc
        self.m = ndvi_kc
        self.crop = CROPS["aycicegi"]
        self.planting = date(2026, 4, 4)

    def test_mapping(self):
        c = self.crop
        self.assertAlmostEqual(self.m.ndvi_to_kcb(0.10, c), 0.15)          # bare soil: Kc_min
        self.assertAlmostEqual(self.m.ndvi_to_kcb(0.85, c), c.kcb_mid)     # full cover
        half = (self.m.NDVI_SOIL + self.m.NDVI_FULL) / 2
        mid = self.m.ndvi_to_kcb(half, c)
        # at half cover Kcb is above the linear mean because of the leaf area effect (Kd = fc^(1/(1+h)))
        self.assertGreater(mid, (0.15 + c.kcb_mid) / 2)
        self.assertLess(mid, c.kcb_mid)
        # yellowing plant: Kcb falls as NDVI falls (there is no separate "late stage" floor)
        self.assertLess(self.m.ndvi_to_kcb(0.3, c), self.m.ndvi_to_kcb(0.6, c))

    def test_cloud_dip_removed_but_hail_kept(self):
        d = lambda m, dd: date(2026, m, dd)
        dip = [(d(5, 1), 0.7), (d(5, 6), 0.3), (d(5, 11), 0.72)]
        self.assertEqual(len(self.m.drop_cloud_dips(dip)), 2)
        hail = [(d(5, 1), 0.7), (d(5, 6), 0.4), (d(5, 11), 0.42), (d(5, 16), 0.45)]
        self.assertEqual(len(self.m.drop_cloud_dips(hail)), 4)

    def test_interpolation_and_gaps(self):
        d0, d1 = date(2026, 5, 1), date(2026, 5, 11)
        daily = self.m.interpolate_daily([(d0, 0.2), (d1, 0.6)], d0, d1)
        self.assertAlmostEqual(daily[date(2026, 5, 6)], 0.4)
        far = self.m.interpolate_daily([(d0, 0.2), (date(2026, 7, 1), 0.6)], d0, date(2026, 7, 1))
        self.assertNotIn(date(2026, 6, 1), far)  # its middle is more than 20 days from both observations

    def test_sparse_field_uses_less_water(self):
        """A sparse field (NDVI at most 0.5) consumes less water than the table's ideal field."""
        from agro_engine.analysis.backtest import simulate
        wx = [(self.planting + timedelta(days=i), 5.0, 0.0) for i in range(130)]
        # a field that follows the table's curve (development, ripening) but whose greenness stays at 0.5 at the peak
        ndvi = lambda i: 0.15 + 0.35 * (kcb_on_day(self.crop, i) - 0.15) / (self.crop.kcb_mid - 0.15)
        obs = [(self.planting + timedelta(days=i), ndvi(i)) for i in range(0, 130, 5)]
        kc = self.m.kcb_series(obs, self.crop, self.planting, wx[-1][0])
        f = Field(self.crop, SOILS["tin"], self.planting)
        table = simulate(f, wx, None, auto=True, forecast="yok")
        sat = simulate(f, wx, None, auto=True, forecast="yok", kc_overrides=kc)
        # the plant's transpiration falls markedly (evaporation depends on wetting frequency; not compared here)
        self.assertLess(sum(s.transpiration for s in sat.history), 0.95 * sum(s.transpiration for s in table.history))
        self.assertLess(sum(s.etc for s in sat.history), sum(s.etc for s in table.history))
        mid = [s for s in sat.history if 70 <= s.dap < 100]
        self.assertTrue(all(s.kcb < 0.9 * self.crop.kcb_mid for s in mid))
        self.assertLess(sum(s.irrigation for s in sat.history),
                        sum(s.irrigation for s in table.history))


class TestDisease(unittest.TestCase):
    def hours(self, start, days, night_t, day_t, night_rh, day_rh, rain_days=()):
        from datetime import datetime
        from agro_engine.disease.rules import Hour
        out = []
        for k in range(days):
            d = start + timedelta(days=k)
            for h in range(24):
                night = h < 7 or h >= 21
                rain = 2.0 if (k in rain_days and 14 <= h < 17) else 0.0
                out.append(Hour(datetime(d.year, d.month, d.day, h),
                                night_t if night else day_t,
                                night_rh if night else day_rh, rain))
        return out

    def test_cool_wet_nights_raise_yellow_rust(self):
        from agro_engine.disease.rules import analyse
        wet = analyse(self.hours(date(2026, 4, 1), 20, 9, 16, 95, 60), "bugday")
        dry = analyse(self.hours(date(2026, 4, 1), 20, 9, 16, 60, 35), "bugday")
        self.assertTrue(wet["sari_pas"].periods)
        self.assertFalse(dry["sari_pas"].periods)
        self.assertFalse(any(dry["sari_pas"].favourable.values()))

    def test_warm_wet_nights_brown_not_yellow(self):
        from agro_engine.disease.rules import analyse
        r = analyse(self.hours(date(2026, 5, 1), 20, 18, 26, 95, 60), "bugday")
        self.assertTrue(r["kahverengi_pas"].periods)
        self.assertFalse(r["sari_pas"].periods)

    def test_fusarium_only_at_flowering(self):
        from agro_engine.disease.rules import analyse
        hs = self.hours(date(2026, 5, 1), 40, 15, 24, 92, 70, rain_days=range(0, 40, 3))
        inside = analyse(hs, "bugday", (date(2026, 5, 15), date(2026, 5, 30)))
        fav = inside["basak_yanikligi"].favourable
        self.assertTrue(any(v for d, v in fav.items() if date(2026, 5, 15) <= d <= date(2026, 5, 30)))
        self.assertFalse(any(v for d, v in fav.items() if d < date(2026, 5, 15) or d > date(2026, 5, 30)))

    def test_barley_diseases(self):
        from agro_engine.disease.rules import analyse
        r = analyse(self.hours(date(2026, 4, 1), 10, 10, 18, 92, 70, rain_days=range(10)), "arpa")
        self.assertIn("yaprak_lekesi", r)
        self.assertNotIn("septoria", r)

    def test_cli_offline(self):
        import csv, os, tempfile
        from agro_engine.cli import main
        tmp = tempfile.mkdtemp()
        p = os.path.join(tmp, "saatlik.csv")
        with open(p, "w", newline="") as f:
            w = csv.writer(f); w.writerow(["zaman", "sicaklik", "nem", "yagis"])
            for h in self.hours(date(2026, 4, 1), 30, 9, 17, 95, 65, rain_days=(3, 8, 13)):
                w.writerow([h.time.isoformat(), h.temp, h.rh, h.precip])
        out = os.path.join(tmp, "hst")
        main(["hastalik", "--crop", "bugday", "--start", "2026-04-01", "--end", "2026-04-30",
                       "--hourly-csv", p, "--out", out])
        self.assertTrue(os.path.exists(out + ".png"))
        with open(out + ".csv", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 30)


if __name__ == "__main__":
    unittest.main()
