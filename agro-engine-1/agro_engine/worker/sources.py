"""External data sources. The pipeline uses them through an interface; fakes are given in tests."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Protocol

from ..field.geometry import FieldGeom, field_mask
from ..optical.scene import FieldScene, load_field_scene
from ..reporting import SILENT, Reporter

#: The Open-Meteo archive arrives a few days late; the latest days are taken from the forecast endpoint.
ARCHIVE_LAG_DAYS = 6
FORECAST_DAYS = 7


class Sources(Protocol):
    def optical(self, geom: FieldGeom, start: date, end: date) -> FieldScene: ...
    def radar(self, geom: FieldGeom, start: date, end: date): ...
    def weather(self, lat: float, lon: float, start: date, end: date, today: date): ...
    def hourly(self, lat: float, lon: float, start: date, end: date, today: date | None = None): ...


class LiveSources:
    """Earth Search (Sentinel-2), Planetary Computer (Sentinel-1), Open-Meteo. Satellite data is cached."""

    def __init__(self, offline: bool = False, workers: int = 8, reporter: Reporter = SILENT):
        self.offline = offline
        self.workers = workers
        self.reporter = reporter

    def optical(self, geom, start, end):
        return load_field_scene(geom, start.isoformat(), end.isoformat(), offline=self.offline,
                                workers=self.workers, reporter=self.reporter)

    def radar(self, geom, start, end):
        """(field mask, passes)"""
        from ..radar import cache, stac
        if self.offline:
            gbox, acqs = cache.load_offline(geom.bbox, geom.epsg, start.isoformat(), end.isoformat(),
                                            reporter=self.reporter)
        else:
            items = stac.search_items(geom.bbox, start.isoformat(), end.isoformat())
            gbox, acqs = cache.load_acquisitions(items, geom.bbox, geom.epsg, workers=self.workers,
                                                 reporter=self.reporter)
        return field_mask(gbox, geom.utm), acqs

    def weather(self, lat, lon, start, end, today):
        """(past days, forecast from today)"""
        from ..weather.openmeteo import fetch_forecast, fetch_history
        observed = []
        archive_end = min(end, today - timedelta(days=ARCHIVE_LAG_DAYS))
        if start <= archive_end:
            observed = fetch_history(lat, lon, start, archive_end)
        recent = fetch_forecast(lat, lon, days=FORECAST_DAYS, past_days=ARCHIVE_LAG_DAYS + 1)
        have = {w.day for w in observed}
        observed += [w for w in recent if w.day < today and w.day not in have and start <= w.day <= end]
        forecast = [w for w in recent if w.day >= today]
        return sorted(observed, key=lambda w: w.day), forecast

    def hourly(self, lat, lon, start, end, today: date | None = None):
        """Hourly weather; as with daily, the latest days the archive does not cover come from the forecast endpoint."""
        from ..weather.openmeteo import fetch_hourly, fetch_hourly_recent
        today = today or date.today()
        archive_end = min(end, today - timedelta(days=ARCHIVE_LAG_DAYS))
        hours = fetch_hourly(lat, lon, start, archive_end) if start <= archive_end else []
        if end > archive_end:
            have = {h.time for h in hours}
            recent = fetch_hourly_recent(lat, lon, past_days=ARCHIVE_LAG_DAYS + 1)
            hours += [h for h in recent
                      if h.time not in have and start <= h.time.date() <= end and h.time.date() < today]
        return sorted(hours, key=lambda h: h.time)
