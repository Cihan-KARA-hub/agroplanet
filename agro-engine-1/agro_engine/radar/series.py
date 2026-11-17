"""Radar time series and wetting detection.

Radar (C band) is sensitive to the wetness of the top few cm of soil: when the soil gets wet
backscatter (VV) rises. Each pass's VV is compared with the seasonal level of the same orbit;
clear rises are separated into "yağmur" (rain) or "sulama adayı" (irrigation candidate) according to the rainfall data.
"sulama adayı" olarak ayrılır.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import numpy as np

from ..config import (ANOMALY_WINDOW_DAYS, RADAR_MIN_VALID, RAIN_FOR_WET_MM,
                      RAIN_LOOKBACK_DAYS, WET_THRESHOLD_DB)
from .cache import Acquisition


@dataclass
class RadarObservation:
    time: datetime
    orbit: str            # "asc14", "des94"
    vv_db: float
    vh_db: float
    vh_vv_db: float       # high = more vegetation
    pixels: int
    vv_anomaly: float = float("nan")   # deviation from the same orbit's seasonal level

    @property
    def day(self) -> date:
        return self.time.date()


def to_db(x):
    return 10 * math.log10(x) if x and x > 0 else float("nan")


def field_series(acqs: list[Acquisition], mask, min_valid=RADAR_MIN_VALID) -> list[RadarObservation]:
    """The field mean is taken in linear power, then converted to dB (the correct way for speckle noise)."""
    n = int(mask.sum())
    rows = []
    for a in acqs:
        vv, vh = a.vv, a.vh
        ok = mask & np.isfinite(vv) & (vv > 0) & np.isfinite(vh) & (vh > 0)
        if n == 0 or ok.sum() < min_valid * n:
            continue
        mvv, mvh = float(vv[ok].mean()), float(vh[ok].mean())
        t = datetime.strptime(a.key[:10], "%Y-%m-%d")
        rows.append(RadarObservation(t, a.key.split("_")[1], to_db(mvv), to_db(mvh),
                                     to_db(mvh) - to_db(mvv), int(ok.sum())))
    rows.sort(key=lambda r: r.time)
    return rows


def add_anomalies(rows: list[RadarObservation], window_days=ANOMALY_WINDOW_DAYS):
    """Each pass's VV is compared with the median of the other passes of the SAME orbit within ±window_days
    (excluding the pass itself). This eliminates the angle difference between orbits;
    what remains is the deviation from the seasonal level."""
    for r in rows:
        same = [s.vv_db for s in rows if s.orbit == r.orbit and s is not r
                and abs((s.day - r.day).days) <= window_days]
        r.vv_anomaly = r.vv_db - float(np.median(same)) if len(same) >= 2 else float("nan")
    return rows


def detect_wet(rows, threshold_db=WET_THRESHOLD_DB) -> list[RadarObservation]:
    return [r for r in rows if np.isfinite(r.vv_anomaly) and r.vv_anomaly >= threshold_db]


@dataclass
class WetEvent:
    obs: RadarObservation
    kind: str                 # "yağmur" (rain) | "sulama" (irrigation) | "sulama adayı" (irrigation candidate) | "ıslanma" (wetting; rain data missing)
    rain_mm: float | None


def classify(events, rain_by_day: dict[date, float] | None, rain_mm=RAIN_FOR_WET_MM,
             lookback=RAIN_LOOKBACK_DAYS, irrigation_days: set[date] | frozenset = frozenset()
             ) -> list[WetEvent]:
    """The cause of the wetting, looking at the previous `lookback` days including the pass day:
      - if there is a recorded irrigation, "sulama" (irrigation),
      - if rain >= rain_mm, "yağmur" (rain),
      - if the pass day is after the latest rainfall data available, "ıslanma" (wetting; the cause is not yet known;
        when weather data lags behind the radar, counting the missing days as "no rain" would raise a false alarm
        of unrecorded irrigation),
      - otherwise "sulama adayı" (irrigation candidate: no rain, no record: it may be unrecorded irrigation)."""
    out = []
    for e in events:
        window = [e.day - timedelta(days=i) for i in range(lookback + 1)]
        if any(d in irrigation_days for d in window):
            rain = sum(rain_by_day.get(d, 0.0) for d in window) if rain_by_day else None
            out.append(WetEvent(e, "sulama", rain))
            continue
        if rain_by_day is None or not rain_by_day or e.day > max(rain_by_day):
            out.append(WetEvent(e, "ıslanma", None))
            continue
        rain = sum(rain_by_day.get(d, 0.0) for d in window)
        out.append(WetEvent(e, "yağmur" if rain >= rain_mm else "sulama adayı", rain))
    return out


def check_known(rows, known: list[date], threshold_db=WET_THRESHOLD_DB, max_lag=3):
    """For every known irrigation: is there a radar pass within the next max_lag days, and was
    wetting seen? A list of (day, "görüldü" (seen) | "görülmedi" (not seen) | "geçiş yok" (no pass), wettest pass)."""
    res = []
    for k in known:
        nxt = [r for r in rows if 0 <= (r.day - k).days <= max_lag]
        if not nxt:
            res.append((k, "geçiş yok", None))
            continue
        r = max(nxt, key=lambda x: x.vv_anomaly if np.isfinite(x.vv_anomaly) else -99)
        hit = np.isfinite(r.vv_anomaly) and r.vv_anomaly >= threshold_db
        res.append((k, "görüldü" if hit else "görülmedi", r))
    return res
