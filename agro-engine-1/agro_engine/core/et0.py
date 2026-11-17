"""FAO-56 Penman-Monteith reference evapotranspiration (ET0), daily time step.

Source: Allen et al. (1998), FAO Irrigation and Drainage Paper 56, Chapter 3.
All units are the same as in FAO-56: temperature °C, radiation MJ m-2 day-1,
wind m s-1 (at 2 m height), pressure kPa, ET0 mm day-1.
"""
from __future__ import annotations

import math

SIGMA = 4.903e-9  # Stefan-Boltzmann, MJ K-4 m-2 day-1
GSC = 0.0820      # solar constant, MJ m-2 min-1


def sat_vapour_pressure(t: float) -> float:
    """e°(T), kPa (Denk. 11)."""
    return 0.6108 * math.exp(17.27 * t / (t + 237.3))


def slope_svp(t: float) -> float:
    """Δ, slope of the saturation vapour pressure curve, kPa °C-1 (Eq. 13)."""
    return 4098 * sat_vapour_pressure(t) / (t + 237.3) ** 2


def psychrometric_constant(elevation_m: float) -> float:
    """γ, kPa °C-1 (Denk. 7-8)."""
    p = 101.3 * ((293 - 0.0065 * elevation_m) / 293) ** 5.26
    return 0.665e-3 * p


def wind_at_2m(u_z: float, z_m: float) -> float:
    """Reduces wind measured at height z to 2 m (Eq. 47)."""
    return u_z * 4.87 / math.log(67.8 * z_m - 5.42)


def extraterrestrial_radiation(lat_deg: float, doy: int) -> float:
    """Ra, MJ m-2 day-1 (Eq. 21)."""
    phi = math.radians(lat_deg)
    dr = 1 + 0.033 * math.cos(2 * math.pi / 365 * doy)
    delta = 0.409 * math.sin(2 * math.pi / 365 * doy - 1.39)
    ws = math.acos(max(-1.0, min(1.0, -math.tan(phi) * math.tan(delta))))
    return (24 * 60 / math.pi) * GSC * dr * (
        ws * math.sin(phi) * math.sin(delta)
        + math.cos(phi) * math.cos(delta) * math.sin(ws)
    )


def daylight_hours(lat_deg: float, doy: int) -> float:
    """N, saat (Denk. 34)."""
    phi = math.radians(lat_deg)
    delta = 0.409 * math.sin(2 * math.pi / 365 * doy - 1.39)
    ws = math.acos(max(-1.0, min(1.0, -math.tan(phi) * math.tan(delta))))
    return 24 / math.pi * ws


def rs_from_sunshine(n_hours: float, lat_deg: float, doy: int,
                     a_s: float = 0.25, b_s: float = 0.50) -> float:
    """Rs from sunshine duration (Eq. 35)."""
    ra = extraterrestrial_radiation(lat_deg, doy)
    return (a_s + b_s * n_hours / daylight_hours(lat_deg, doy)) * ra


def et0_penman_monteith(
    *,
    tmax: float,
    tmin: float,
    rs: float,
    u2: float,
    lat_deg: float,
    elevation_m: float,
    doy: int,
    rh_max: float | None = None,
    rh_min: float | None = None,
    ea: float | None = None,
    albedo: float = 0.23,
) -> float:
    """Daily ET0, mm day-1 (Eq. 6).

    Priority for the actual vapour pressure: ea if given, otherwise RHmax/RHmin
    (Eq. 17), otherwise the assumption of saturation at Tmin (Eq. 48).
    """
    tmean = (tmax + tmin) / 2
    es = (sat_vapour_pressure(tmax) + sat_vapour_pressure(tmin)) / 2
    if ea is None:
        if rh_max is not None and rh_min is not None:
            ea = (sat_vapour_pressure(tmin) * rh_max / 100
                  + sat_vapour_pressure(tmax) * rh_min / 100) / 2
        else:
            ea = sat_vapour_pressure(tmin)

    delta = slope_svp(tmean)
    gamma = psychrometric_constant(elevation_m)

    ra = extraterrestrial_radiation(lat_deg, doy)
    rso = (0.75 + 2e-5 * elevation_m) * ra
    rns = (1 - albedo) * rs
    rel_rs = min(rs / rso, 1.0) if rso > 0 else 0.0
    rnl = (SIGMA * ((tmax + 273.16) ** 4 + (tmin + 273.16) ** 4) / 2
           * (0.34 - 0.14 * math.sqrt(max(ea, 0.0)))
           * (1.35 * rel_rs - 0.35))
    rn = rns - rnl
    g = 0.0  # soil heat flux is neglected on a daily time step (Eq. 42)

    num = 0.408 * delta * (rn - g) + gamma * 900 / (tmean + 273) * u2 * (es - ea)
    den = delta + gamma * (1 + 0.34 * u2)
    return max(num / den, 0.0)
