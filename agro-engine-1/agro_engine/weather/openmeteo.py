"""Open-Meteo client (standard library only).

The archive API is used for the past, the forecast API for today and later.
Note: Open-Meteo is free for non-commercial use; before the product is sold the
licence terms and the daily variable names must be confirmed from the official documentation.
"""
from __future__ import annotations

import json
import time
import urllib.error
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
#: For the FAO-56 Kc climate adjustment (Eq. 62, 70, 72): mean wind and minimum relative humidity.
#: If an endpoint does not support them (HTTP 400) the request is repeated without them.
CLIMATE_VARS = ["wind_speed_10m_mean", "relative_humidity_2m_min"]
WIND_HEIGHT_M = 10.0


@dataclass
class DailyWeather:
    day: date
    tmax: float | None
    tmin: float | None
    precip: float
    et0: float
    rs: float | None
    u2: float | None = None      # mean wind at 2 m, m/s
    rh_min: float | None = None  # day's minimum relative humidity, %


#: Number of attempts and wait between attempts (s, growing exponentially) on temporary network errors.
RETRIES = 3
RETRY_WAIT_S = 2.0


def _get(url: str, params: dict) -> dict:
    """GET + JSON. Retries on connection errors, timeouts and 429/5xx responses;
    4xx (bad request) fails immediately, because retrying does not fix it."""
    full = f"{url}?{urllib.parse.urlencode(params)}"
    for attempt in range(RETRIES):
        try:
            with urllib.request.urlopen(full, timeout=30) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500 or attempt == RETRIES - 1:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == RETRIES - 1:
                raise
        time.sleep(RETRY_WAIT_S * 2 ** attempt)
    raise AssertionError("ulaşılamaz")


def _parse(payload: dict) -> list[DailyWeather]:
    from ..core.et0 import wind_at_2m
    d = payload["daily"]
    wind = d.get("wind_speed_10m_mean")
    rh = d.get("relative_humidity_2m_min")
    out = []
    for i, t in enumerate(d["time"]):
        u10 = wind[i] if wind else None
        out.append(DailyWeather(
            day=date.fromisoformat(t),
            tmax=d["temperature_2m_max"][i],
            tmin=d["temperature_2m_min"][i],
            precip=d["precipitation_sum"][i] or 0.0,
            et0=d["et0_fao_evapotranspiration"][i] or 0.0,
            rs=d["shortwave_radiation_sum"][i],
            u2=wind_at_2m(u10, WIND_HEIGHT_M) if u10 is not None else None,
            rh_min=rh[i] if rh else None,
        ))
    return out


def _daily(url: str, params: dict) -> list[DailyWeather]:
    """Daily data; if the climate variables are rejected it retries without them (missing climate data
    does not stop the calculation; FAO-56's standard conditions are assumed)."""
    base = {**params, "timezone": "auto", "wind_speed_unit": "ms"}
    try:
        return _parse(_get(url, {**base, "daily": ",".join(DAILY_VARS + CLIMATE_VARS)}))
    except urllib.error.HTTPError as e:
        if e.code != 400:
            raise
        return _parse(_get(url, {**base, "daily": ",".join(DAILY_VARS)}))


def fetch_history(lat: float, lon: float, start: date, end: date) -> list[DailyWeather]:
    return _daily(ARCHIVE_URL, {"latitude": lat, "longitude": lon,
                                "start_date": start.isoformat(), "end_date": end.isoformat()})


HOURLY_VARS = "temperature_2m,relative_humidity_2m,precipitation"


def _parse_hourly(payload: dict):
    from datetime import datetime
    from ..disease.rules import Hour
    p = payload["hourly"]
    out = []
    for t, tc, rh, pr in zip(p["time"], p["temperature_2m"], p["relative_humidity_2m"],
                             p["precipitation"]):
        if tc is None or rh is None:
            continue
        out.append(Hour(datetime.fromisoformat(t), tc, rh, pr or 0.0))
    return out


def fetch_hourly(lat: float, lon: float, start: date, end: date):
    """Hourly temperature, relative humidity and rain (for disease risk), from the archive."""
    return _parse_hourly(_get(ARCHIVE_URL, {
        "latitude": lat, "longitude": lon,
        "start_date": start.isoformat(), "end_date": end.isoformat(),
        "hourly": HOURLY_VARS, "timezone": "auto",
    }))


def fetch_hourly_recent(lat: float, lon: float, past_days: int, forecast_days: int = 1):
    """Hourly data for the latest days the archive does not yet cover (from the forecast endpoint)."""
    return _parse_hourly(_get(FORECAST_URL, {
        "latitude": lat, "longitude": lon,
        "past_days": past_days, "forecast_days": forecast_days,
        "hourly": HOURLY_VARS, "timezone": "auto",
    }))


def fetch_forecast(lat: float, lon: float, days: int = 7, past_days: int = 0) -> list[DailyWeather]:
    return _daily(FORECAST_URL, {"latitude": lat, "longitude": lon,
                                 "forecast_days": days, "past_days": past_days})
