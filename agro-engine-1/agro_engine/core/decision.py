"""Irrigation decision: the live recommendation and the retrospective test use the same rule.

Rules (in order):
  1. No irrigation if it is outside the crop season or past the irrigation cut-off day.
  2. No irrigation if the depletion in the root zone has not exceeded the readily available water (RAW).
  3. If the effective rain expected within the next `horizon_days` days covers at least
     `rain_cover_frac` of the deficit that needs to be closed, irrigation is postponed.
  4. Otherwise the net water that brings the root zone to field capacity is applied.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..config import EFFECTIVE_RAIN_FRAC, HORIZON_DAYS, RAIN_COVER_FRAC
from .crops import Crop
from .water_balance import DayState


@dataclass
class Decision:
    irrigate: bool
    net_mm: float
    reason: str  # "sezon_disi" | "kesildi" | "gerek_yok" | "yagmur_bekleniyor" | "sula"
    expected_rain_mm: float = 0.0


def effective_rain(precip: float, et0: float) -> float:
    """The same threshold as the water balance: rain below 20% of ET0 is ineffective."""
    return precip if precip >= EFFECTIVE_RAIN_FRAC * et0 else 0.0


def decide(state: DayState, crop: Crop, forecast: list[tuple[float, float]] | None,
           horizon_days: int = HORIZON_DAYS,
           rain_cover_frac: float = RAIN_COVER_FRAC) -> Decision:
    """`state`: the state at the end of the day. `forecast`: (rain, ET0) pairs
    from the next day on; if None, no forecast is used."""
    if not state.in_season:
        return Decision(False, 0.0, "sezon_disi")
    if state.dap > crop.irrigation_cutoff_dap:
        return Decision(False, 0.0, "kesildi")
    if not state.needs_water:
        return Decision(False, 0.0, "gerek_yok")

    need = state.dr
    if forecast:
        rain = sum(effective_rain(p, e) for p, e in forecast[:horizon_days])
        if rain >= rain_cover_frac * need:
            return Decision(False, 0.0, "yagmur_bekleniyor", rain)
        return Decision(True, need, "sula", rain)
    return Decision(True, need, "sula")
