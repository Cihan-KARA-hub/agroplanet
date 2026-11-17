"""Open-Meteo istemcisi (yalnızca standart kütüphane).

Geçmiş için arşiv API'si, bugün ve sonrası için tahmin API'si kullanılır.
Not: Open-Meteo ticari olmayan kullanımda ücretsizdir; ürün satılmadan önce
lisans koşulları ve günlük değişken adları resmi dokümandan teyit edilmeli.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

DAILY_VARS = [
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "et0_fao_evapotranspiration",
    "shortwave_radiation_sum",
]


@dataclass
class DailyWeather:
    day: date
    tmax: float | None
    tmin: float | None
    precip: float
    et0: float
    rs: float | None


def _get(url: str, params: dict) -> dict:
    full = f"{url}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(full, timeout=30) as resp:
        return json.loads(resp.read().decode())


def _parse(payload: dict) -> list[DailyWeather]:
    d = payload["daily"]
    out = []
    for i, t in enumerate(d["time"]):
        out.append(DailyWeather(
            day=date.fromisoformat(t),
            tmax=d["temperature_2m_max"][i],
            tmin=d["temperature_2m_min"][i],
            precip=d["precipitation_sum"][i] or 0.0,
            et0=d["et0_fao_evapotranspiration"][i] or 0.0,
            rs=d["shortwave_radiation_sum"][i],
        ))
    return out


def fetch_history(lat: float, lon: float, start: date, end: date) -> list[DailyWeather]:
    return _parse(_get(ARCHIVE_URL, {
        "latitude": lat, "longitude": lon,
        "start_date": start.isoformat(), "end_date": end.isoformat(),
        "daily": ",".join(DAILY_VARS), "timezone": "auto",
    }))


def fetch_hourly(lat: float, lon: float, start: date, end: date):
    """Saatlik sıcaklık, bağıl nem ve yağış (hastalık riski için)."""
    from datetime import datetime
    from .disease import Hour
    p = _get(ARCHIVE_URL, {
        "latitude": lat, "longitude": lon,
        "start_date": start.isoformat(), "end_date": end.isoformat(),
        "hourly": "temperature_2m,relative_humidity_2m,precipitation", "timezone": "auto",
    })["hourly"]
    out = []
    for t, tc, rh, pr in zip(p["time"], p["temperature_2m"], p["relative_humidity_2m"],
                             p["precipitation"]):
        if tc is None or rh is None:
            continue
        out.append(Hour(datetime.fromisoformat(t), tc, rh, pr or 0.0))
    return out


def fetch_forecast(lat: float, lon: float, days: int = 7, past_days: int = 0) -> list[DailyWeather]:
    return _parse(_get(FORECAST_URL, {
        "latitude": lat, "longitude": lon,
        "forecast_days": days, "past_days": past_days,
        "daily": ",".join(DAILY_VARS), "timezone": "auto",
    }))
