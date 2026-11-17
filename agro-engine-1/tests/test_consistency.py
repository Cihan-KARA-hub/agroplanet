"""Tests of the engine's internal consistency fixes (no network or satellite library needed)."""
import unittest
import urllib.error
from datetime import date, datetime, timedelta
from unittest import mock

from agro_engine.analysis.ndvi_kc import forecast_kcb
from agro_engine.core.crops import CROPS, kc_on_day, kcb_on_day
from agro_engine.disease.rules import Hour
from agro_engine.radar.series import RadarObservation, classify
from agro_engine.weather import openmeteo
from agro_engine.worker import sources as sources_mod
from agro_engine.worker.model import SeasonTarget


def season(**kw):
    base = dict(id=1, crop_code="bugday", planting=date(2025, 10, 25), expected_end=None,
                harvest=None, stage_days=None)
    base.update(kw)
    return SeasonTarget(**base)


class TestSeasonFit(unittest.TestCase):
    def test_stages_follow_the_real_harvest(self):
        # The two wheat fields in the blind test: same sowing, harvest on 27 June and 5 July
        for harvest in (date(2026, 6, 27), date(2026, 7, 5)):
            s = season(harvest=harvest)
            crop = s.crop
            self.assertEqual(crop.season_length, (harvest - s.planting).days + 1)
            last = (harvest - s.planting).days
            self.assertGreater(kc_on_day(crop, last), 0, "hasat günü bitki hâlâ su çeker")
            self.assertEqual(kc_on_day(crop, last + 1), 0)

    def test_stage_proportions_are_kept(self):
        b = CROPS["bugday"]
        f = b.fitted_to(480)                       # double
        self.assertEqual((f.l_ini, f.l_dev, f.l_mid, f.l_late), (60, 280, 80, 60))
        self.assertIs(b.fitted_to(b.season_length), b)

    def test_implausible_dates_are_not_fitted(self):
        # sowing year entered wrongly: 25.10.2024 → 27.06.2026 = 610 days
        s = season(planting=date(2024, 10, 25), harvest=date(2026, 6, 27))
        self.assertFalse(s.length_plausible)
        self.assertEqual(s.crop.season_length, CROPS["bugday"].season_length)
        self.assertIn("611 gün", s.date_warning)   # including the sowing and harvest day
        self.assertIsNone(season(harvest=date(2026, 6, 27)).date_warning)

    def test_explicit_stages_win_and_unknown_end_keeps_table(self):
        self.assertEqual(season(stage_days=[20, 150, 40, 30], harvest=date(2026, 7, 5)).crop.l_ini, 20)
        self.assertEqual(season().crop.season_length, CROPS["bugday"].season_length)
        self.assertEqual(season().end, date(2025, 10, 25) + timedelta(days=239))


class TestForecastKcb(unittest.TestCase):
    def test_keeps_field_ratio_and_follows_table_shape(self):
        crop = CROPS["misir"]
        planting = date(2026, 5, 1)
        today = planting + timedelta(days=50)          # during the development stage
        table_today = kcb_on_day(crop, 50)
        days = [today + timedelta(days=i) for i in range(1, 4)]
        kcb = forecast_kcb(crop, planting, today, 0.5 * table_today, days)   # seyrek tarla
        for d in days:
            self.assertAlmostEqual(kcb[d], 0.5 * kcb_on_day(crop, (d - planting).days))
        self.assertGreater(kcb[days[-1]], kcb[days[0]])                     # increases like the table

    def test_ratio_is_clamped(self):
        crop = CROPS["misir"]
        planting = date(2026, 5, 1)
        today = planting + timedelta(days=50)
        kcb = forecast_kcb(crop, planting, today, 10.0, [today + timedelta(days=1)])
        self.assertLessEqual(list(kcb.values())[0], 1.5 * crop.kcb_mid)


def wet(day):
    return RadarObservation(datetime(day.year, day.month, day.day, 4), "asc14", -10.0, -16.0, -6.0, 900, 2.5)


class TestRadarClassify(unittest.TestCase):
    def setUp(self):
        self.day = date(2026, 6, 5)
        self.rain = {self.day - timedelta(days=i): 0.0 for i in range(10)}

    def test_dry_and_unrecorded_is_candidate(self):
        self.assertEqual(classify([wet(self.day)], self.rain)[0].kind, "sulama adayı")

    def test_recorded_irrigation(self):
        e = classify([wet(self.day)], self.rain, irrigation_days={self.day - timedelta(days=1)})[0]
        self.assertEqual(e.kind, "sulama")

    def test_pass_after_last_weather_day_is_unknown_not_irrigation(self):
        for i in range(2):                     # the weather data does not yet cover the last two days
            del self.rain[self.day - timedelta(days=i)]
        self.assertEqual(classify([wet(self.day)], self.rain)[0].kind, "ıslanma")

    def test_rain(self):
        self.rain[self.day - timedelta(days=1)] = 12.0
        e = classify([wet(self.day)], self.rain)[0]
        self.assertEqual((e.kind, e.rain_mm), ("yağmur", 12.0))


class TestOpenMeteoRetry(unittest.TestCase):
    def _resp(self):
        m = mock.MagicMock()
        m.__enter__.return_value.read.return_value = b'{"ok": 1}'
        return m

    @mock.patch.object(openmeteo.time, "sleep")
    def test_retries_transient_errors(self, sleep):
        err = urllib.error.URLError("bağlantı koptu")
        with mock.patch.object(openmeteo.urllib.request, "urlopen", side_effect=[err, self._resp()]) as u:
            self.assertEqual(openmeteo._get("http://x", {}), {"ok": 1})
        self.assertEqual(u.call_count, 2)
        sleep.assert_called_once()

    @mock.patch.object(openmeteo.time, "sleep")
    def test_bad_request_fails_at_once(self, sleep):
        err = urllib.error.HTTPError("http://x", 400, "Bad Request", {}, None)
        with mock.patch.object(openmeteo.urllib.request, "urlopen", side_effect=err) as u:
            with self.assertRaises(urllib.error.HTTPError):
                openmeteo._get("http://x", {})
        self.assertEqual(u.call_count, 1)
        sleep.assert_not_called()

    @mock.patch.object(openmeteo.time, "sleep")
    def test_gives_up_after_retries(self, sleep):
        err = urllib.error.HTTPError("http://x", 503, "Unavailable", {}, None)
        with mock.patch.object(openmeteo.urllib.request, "urlopen", side_effect=err) as u:
            with self.assertRaises(urllib.error.HTTPError):
                openmeteo._get("http://x", {})
        self.assertEqual(u.call_count, openmeteo.RETRIES)


class TestHourlyCoversArchiveLag(unittest.TestCase):
    def test_recent_days_come_from_forecast_endpoint(self):
        today = date(2026, 5, 20)
        start, end = date(2026, 5, 1), today - timedelta(days=1)

        def hours(d0, d1):
            out, d = [], d0
            while d <= d1:
                out += [Hour(datetime(d.year, d.month, d.day, h), 12.0, 95.0, 0.0) for h in range(24)]
                d += timedelta(days=1)
            return out

        archive_end = today - timedelta(days=sources_mod.ARCHIVE_LAG_DAYS)
        with mock.patch.object(openmeteo, "fetch_hourly", return_value=hours(start, archive_end)) as a, \
             mock.patch.object(openmeteo, "fetch_hourly_recent",
                               return_value=hours(today - timedelta(days=7), today + timedelta(days=1))):
            got = sources_mod.LiveSources().hourly(40.7, 35.4, start, end, today)
        a.assert_called_once_with(40.7, 35.4, start, archive_end)
        days = sorted({h.time.date() for h in got})
        self.assertEqual(days[0], start)
        self.assertEqual(days[-1], end)                       # including yesterday, today and later are not included
        self.assertEqual(len(got), 24 * len(days))            # overlapping days were not counted twice
        self.assertEqual(len(days), (end - start).days + 1)   # no gaps


if __name__ == "__main__":
    unittest.main()


class TestRadarSigning(unittest.TestCase):
    def _item(self, href):
        import pystac
        it = pystac.Item("x", None, None, datetime(2026, 7, 1), {})
        it.add_asset("vv", pystac.Asset(href))
        return it

    def test_local_items_untouched(self):
        try:
            import pystac  # noqa: F401
        except ImportError:  # pragma: no cover
            self.skipTest("pystac yok")
        from agro_engine.radar.stac import signed
        local = [self._item("/tmp/vv.tif")]
        self.assertEqual(signed(local), local)

    def test_planetary_items_signed_at_download_time(self):
        try:
            import pystac  # noqa: F401
        except ImportError:  # pragma: no cover
            self.skipTest("pystac yok")
        import sys
        from agro_engine.radar.stac import signed
        fake = mock.MagicMock()
        fake.sign.side_effect = lambda it: ("imzalı", it.id)
        with mock.patch.dict(sys.modules, {"planetary_computer": fake}):
            out = signed([self._item("https://x.blob.core.windows.net/a/vv.tif")])
        self.assertEqual(out, [("imzalı", "x")])
