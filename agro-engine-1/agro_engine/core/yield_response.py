"""Yield loss from water deficit (FAO-33)."""
from __future__ import annotations

from .crops import Crop
from .water_balance import DayState


def yield_ratio(hist: list[DayState], crop: Crop) -> float:
    """1 - Ya/Ym = Ky (1 - ETa/ETm). Season total, approximate: the stage in which the water
    shortage occurred is not weighted separately."""
    etm = sum(s.etc for s in hist)
    eta = sum(s.etc_adj for s in hist)
    if etm == 0:
        return 1.0
    return max(0.0, 1 - crop.ky * (1 - eta / etm))
