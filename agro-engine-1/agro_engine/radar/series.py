"""Radar zaman serisi ve ıslanma tespiti.

Radar (C bandı) toprağın üst birkaç cm'sindeki ıslaklığa duyarlıdır: toprak ıslanınca
geri saçılım (VV) yükselir. Her geçişin VV'si aynı yörüngenin mevsimsel seviyesiyle
karşılaştırılır; belirgin yükselmeler yağış verisine göre "yağmur" ya da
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
    vh_vv_db: float       # yüksek = daha çok bitki
    pixels: int
    vv_anomaly: float = float("nan")   # aynı yörüngenin mevsimsel seviyesinden sapma

    @property
    def day(self) -> date:
        return self.time.date()


def to_db(x):
    return 10 * math.log10(x) if x and x > 0 else float("nan")


def field_series(acqs: list[Acquisition], mask, min_valid=RADAR_MIN_VALID) -> list[RadarObservation]:
    """Tarla ortalaması doğrusal güçte alınır, sonra dB'ye çevrilir (benek gürültüsü için doğru yol)."""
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
    """Her geçişin VV'si, AYNI yörüngenin ±window_days içindeki diğer geçişlerinin
    medyanıyla karşılaştırılır (geçişin kendisi hariç). Yörüngeler arası açı farkı
    böylece elenir; geriye mevsimsel seviyeden sapma kalır."""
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
    kind: str                 # "yağmur" | "sulama" | "sulama adayı" | "ıslanma" (yağış verisi eksik)
    rain_mm: float | None


def classify(events, rain_by_day: dict[date, float] | None, rain_mm=RAIN_FOR_WET_MM,
             lookback=RAIN_LOOKBACK_DAYS, irrigation_days: set[date] | frozenset = frozenset()
             ) -> list[WetEvent]:
    """Islanmanın sebebi, geçiş günü dahil önceki `lookback` güne bakılarak:
      - kayıtlı bir sulama varsa "sulama",
      - yağış >= rain_mm ise "yağmur",
      - geçiş günü eldeki son yağış verisinden sonraysa "ıslanma" (sebep henüz bilinmiyor;
        hava verisi radardan geride kaldığında eksik günleri "yağmur yoktu" saymak kayıtsız
        sulama diye yanlış alarm verir),
      - aksi halde "sulama adayı" (yağmur yok, kayıt yok: kayıtsız sulama olabilir)."""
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
    """Bilinen her sulama için: sonraki max_lag gün içinde radar geçişi var mı, ıslanma
    görüldü mü? (gün, "görüldü" | "görülmedi" | "geçiş yok", en ıslak geçiş) listesi."""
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
