"""Worker: season windows and pipeline flow (without a database or network, with a fake store and sources)."""
import unittest
from datetime import date, timedelta

from agro_engine.field.geometry import FieldGeom
from agro_engine.weather.openmeteo import DailyWeather
from agro_engine.worker.model import FieldTarget, IrrigationRecord, SeasonTarget
from agro_engine.worker.pipeline import FieldPipeline, FieldResult

try:
    from shapely.geometry import box
    HAVE_SHAPELY = True
except ImportError:  # pragma: no cover
    HAVE_SHAPELY = False


class FakeRepo:
    """The face of EngineRepository that the pipeline uses; keeps what is written in memory."""

    def __init__(self):
        self.weather, self.forecast, self.wb, self.recs, self.summaries = {}, {}, {}, {}, {}
        self.commits = self.rollbacks = 0

    def upsert_weather(self, fid, days):
        for w in days:
            self.weather[(fid, w.day)] = w

    def upsert_forecast(self, fid, issued, days):
        self.forecast[(fid, issued)] = list(days)

    def weather_days(self, fid, start, end):
        return sorted((d, w.et0, w.precip, w.u2, w.rh_min) for (f, d), w in self.weather.items()
                      if f == fid and start <= d <= end)

    def weather_between(self, fid, start, end):
        return [(d, e, p) for d, e, p, _, _ in self.weather_days(fid, start, end)]

    def replace_water_balance(self, sid, history, kc_source):
        self.wb[sid] = list(history)

    def upsert_recommendation(self, sid, issued, r):
        self.recs[(sid, issued)] = r

    def replace_assessment(self, sid, rows):
        self.assessments = getattr(self, "assessments", {})
        self.assessments[sid] = list(rows)

    def upsert_summary(self, sid, **values):
        self.summaries[sid] = values

    def update_sync(self, *a):
        pass

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class DryWeather:
    """A hot summer without rain: irrigation should be needed."""

    def weather(self, lat, lon, start, end, today):
        days = [start + timedelta(days=i) for i in range((min(end, today - timedelta(days=1)) - start).days + 1)]
        obs = [DailyWeather(d, 30, 15, 0.0, 6.0, 25) for d in days]
        fc = [DailyWeather(today + timedelta(days=i), 30, 15, 0.0, 6.0, 25) for i in range(7)]
        return obs, fc

    def optical(self, *a):
        raise RuntimeError("uydu kapalı")

    def radar(self, *a):
        raise RuntimeError("radar kapalı")

    def hourly(self, *a):
        return []


def season(**kw):
    base = dict(id=1, crop_code="aycicegi", planting=date(2026, 4, 4), expected_end=None,
                harvest=None, stage_days=None)
    base.update(kw)
    return SeasonTarget(**base)


class TestModel(unittest.TestCase):
    def test_season_end_and_window(self):
        s = season()
        self.assertEqual(s.end, date(2026, 4, 4) + timedelta(days=129))   # sunflower 130 days
        self.assertTrue(s.is_open)
        w0, w1 = s.window(today=date(2026, 6, 1))
        self.assertEqual(w0, date(2026, 3, 5))
        self.assertEqual(w1, date(2026, 6, 1))        # does not go beyond today
        closed = season(harvest=date(2026, 8, 15))
        self.assertEqual(closed.end, date(2026, 8, 15))
        self.assertFalse(closed.covers(date(2026, 8, 16)))

    @unittest.skipUnless(HAVE_SHAPELY, "shapely yok")
    def test_field_window_spans_all_seasons(self):
        g = FieldGeom(box(35.48, 40.76, 35.49, 40.77), 32636)
        f = FieldTarget(1, "t", g, None, "damla", [
            season(id=1, crop_code="bugday", planting=date(2025, 10, 25), harvest=date(2026, 6, 27)),
            season(id=2, crop_code="aycicegi", planting=date(2027, 4, 4))])
        start, end = f.window(today=date(2027, 5, 1))
        self.assertEqual(start, date(2025, 9, 25))
        self.assertEqual(end, date(2027, 5, 1))
        self.assertEqual(f.season_on(date(2026, 3, 1)).id, 1)
        self.assertIsNone(f.season_on(date(2026, 9, 1)))

    def test_result_status(self):
        r = FieldResult({"hava": "ok", "uydu": "hata"}, ["uydu: x"])
        self.assertEqual(r.status, "partial")
        self.assertEqual(FieldResult({"hava": "ok"}).status, "ok")
        self.assertEqual(FieldResult({"hava": "hata"}, ["x"]).status, "failed")


@unittest.skipUnless(HAVE_SHAPELY, "shapely yok")
class TestPipeline(unittest.TestCase):
    def setUp(self):
        g = FieldGeom(box(35.48, 40.76, 35.49, 40.77), 32636)
        self.today = date(2026, 7, 10)
        self.season = season(irrigations=[IrrigationRecord(date(2026, 7, 1), 150, None)])
        self.field = FieldTarget(1, "Ayçiçeği", g, "kumlu_tin", "salma", [self.season])
        self.repo = FakeRepo()
        self.pipeline = FieldPipeline(self.repo, DryWeather(), assets=None, today=self.today)

    def test_failed_steps_do_not_stop_season_analysis(self):
        res = self.pipeline.run(self.field)
        self.assertEqual(res.steps["hava"], "ok")
        self.assertEqual(res.steps["uydu"], "hata")
        self.assertEqual(res.steps["radar"], "hata")
        self.assertEqual(res.steps["sezon 1"], "ok")      # if there is no satellite, continue with the table Kc
        self.assertEqual(res.status, "partial")
        self.assertEqual(self.repo.rollbacks, 2)

    def test_water_balance_uses_recorded_irrigation_and_recommends(self):
        self.pipeline.run(self.field)
        hist = self.repo.wb[1]
        self.assertEqual(hist[0].day, date(2026, 4, 4))
        self.assertEqual(hist[-1].day, self.today - timedelta(days=1))
        july1 = next(h for h in hist if h.day == date(2026, 7, 1))
        self.assertAlmostEqual(july1.irrigation, 150 * 0.60)          # surface irrigation efficiency
        rec = self.repo.recs[(1, self.today)]
        self.assertEqual(rec.action, "sula")                            # dry summer: time to irrigate
        self.assertIn(rec.reason, ("stres", "yaklasan_stres"))
        self.assertIn("yield_ratio", self.repo.summaries[1])

    def test_no_recommendation_for_rainfed_or_closed_season(self):
        self.field.irrigation_method = "yok"
        self.pipeline.run(self.field)
        self.assertEqual(self.repo.recs, {})
        self.field.irrigation_method = "salma"
        self.season.harvest = date(2026, 7, 5)
        self.repo.recs.clear()
        self.pipeline.run(self.field)
        self.assertEqual(self.repo.recs, {})


if __name__ == "__main__":
    unittest.main()
