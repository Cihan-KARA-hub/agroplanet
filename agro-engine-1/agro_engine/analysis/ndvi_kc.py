"""Daily basal crop coefficient Kcb from the satellite NDVI series (FAO-56 dual coefficient method).

Satellite greenness shows plant transpiration, not evaporation from the soil; so
Kcb, not Kc, is derived from NDVI, and evaporation (Ke) is computed separately in the water balance.

Method (Allen and Pereira 2009, the Kcb-from-cover-fraction approach of FAO-56):

    fc  = (NDVI - NDVI_toprak) / (NDVI_tam - NDVI_toprak)          [0, 1]
    Kd  = min(1, ML · fc, fc^(1 / (1 + h)))                          density coefficient
    h   = plant height on that day ≈ mature height · fc
    Kcb = Kc_min + Kd · (Kcb_tam - Kc_min)

ML = 1.5–2.0: the fraction of leaf area carrying transpiration before full cover is reached.
Kcb_full: Kcb at full cover (the table's Kcb_mid, climate-adjusted). This way, in a sparsely sown,
late-developing, hail-damaged or yellowing field, Kcb falls below the table's "ideal field".

Linear interpolation is done between observations. If a day's distance to the nearest satellite observation
exceeds `max_gap_days`, the table Kcb is used for that day.
"""
from __future__ import annotations

from datetime import date, timedelta

from ..config import CLOUD_DIP, CLOUD_DIP_WINDOW, KC_MAX_GAP_DAYS, KC_MIN, NDVI_FULL, NDVI_SOIL
from ..core.crops import Crop, days_after_planting, kcb_on_day

MAX_GAP_DAYS = KC_MAX_GAP_DAYS


def drop_cloud_dips(obs: list[tuple[date, float]], dip: float = CLOUD_DIP,
                    window_days: int = CLOUD_DIP_WINDOW) -> list[tuple[date, float]]:
    """Discards single dips that escaped the cloud mask: an observation is suspect if it is lower by `dip`
    than both the previous and the next observation and both are within
    `window_days` (i.e. it recovers in a short time).
    Permanent drops (harvest, hail) are kept, because there is no recovery afterwards."""
    if len(obs) < 3:
        return list(obs)
    keep = [obs[0]]
    for i in range(1, len(obs) - 1):
        (d0, v0), (d1, v1), (d2, v2) = obs[i - 1], obs[i], obs[i + 1]
        short = (d2 - d0).days <= window_days
        if short and v0 - v1 > dip and v2 - v1 > dip:
            continue
        keep.append(obs[i])
    keep.append(obs[-1])
    return keep


def interpolate_daily(obs: list[tuple[date, float]], start: date, end: date,
                      max_gap_days: int = MAX_GAP_DAYS) -> dict[date, float]:
    """Linear between observations; no value outside the series or across a long gap."""
    out: dict[date, float] = {}
    if not obs:
        return out
    for (d0, v0), (d1, v1) in zip(obs, obs[1:]):
        span = (d1 - d0).days
        for k in range(span):
            day = d0 + timedelta(days=k)
            if day < start or day > end:
                continue
            if min(k, span - k) > max_gap_days:
                continue
            out[day] = v0 + (v1 - v0) * k / span
    last_d, last_v = obs[-1]
    if start <= last_d <= end:
        out[last_d] = last_v
    return out


#: ML in the density coefficient (Allen and Pereira 2009: 1.5–2.0).
ML = 2.0


def ndvi_to_kcb(ndvi: float, crop: Crop,
                ndvi_soil: float = NDVI_SOIL, ndvi_full: float = NDVI_FULL) -> float:
    fc = min(1.0, max(0.0, (ndvi - ndvi_soil) / (ndvi_full - ndvi_soil)))
    # h: plant height on that day (young plants are short); assumed to grow with the canopy
    h = max(0.05, crop.height_m * fc)
    kd = min(1.0, ML * fc, fc ** (1 / (1 + h))) if fc > 0 else 0.0
    return KC_MIN + kd * (crop.kcb_mid - KC_MIN)


def kcb_series(obs: list[tuple[date, float]], crop: Crop, planting: date, end: date,
               clean: bool = True, **kw) -> dict[date, float]:
    """NDVI-based Kcb for each day in the season; days without data are missing.
    `crop` must be a crop with climate adjustment applied (Kcb_full = Kcb_mid)."""
    if clean:
        obs = drop_cloud_dips(obs)
    daily = interpolate_daily(obs, planting, end, kw.pop("max_gap_days", MAX_GAP_DAYS))
    out = {}
    for day, v in daily.items():
        if kcb_on_day(crop, days_after_planting(day, planting)) == 0:
            continue
        out[day] = ndvi_to_kcb(v, crop, **kw)
    return out


#: Bounds on the satellite/table ratio on forecast days (so that a single bad observation cannot blow up the recommendation).
FORECAST_RATIO_RANGE = (0.3, 1.5)


def forecast_kcb(crop: Crop, planting: date, last_day: date, last_kcb: float,
                 days: list[date]) -> dict[date, float]:
    """Kcb for forecast days: keeps the ratio of the last real day's satellite Kcb to the table Kcb.

    Computing past days with the satellite Kcb and switching to the table on forecast days
    would suddenly make the recommendation assume a different field (the demand of a sparse field
    would jump). Carrying the ratio keeps the field's own condition and follows the table's curve.
    """
    base = kcb_on_day(crop, days_after_planting(last_day, planting))
    lo, hi = FORECAST_RATIO_RANGE
    ratio = min(hi, max(lo, last_kcb / base)) if base > 0 else 1.0
    return {d: kcb_on_day(crop, days_after_planting(d, planting)) * ratio for d in days}
