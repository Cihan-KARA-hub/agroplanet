"""Image quality: haze, thin cloud and snow that the cloud mask (SCL) missed."""
from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from ..config import (HAZE_VEGETATED_NDVI, HAZE_WINDOW_DAYS, MAX_AOT, MAX_BLUE,
                      MAX_BLUE_RISE)

if TYPE_CHECKING:
    from .series import Observation


def flag_haze(obs: "list[Observation]", max_aot: float = MAX_AOT,
              max_rise: float = MAX_BLUE_RISE, window: int = HAZE_WINDOW_DAYS) -> list:
    """Flags hazy dates. Three rules:
      1. Field median AOT > max_aot (aerosol / haze)
      2. Blue reflectance > MAX_BLUE (snow or thick haze; SCL sometimes misses it)
      3. If in the vegetation period (median NDVI of neighbouring days > 0.3), blue reflectance is
         higher by max_rise than the median of the other days within ±window days.
         On bare soil and after harvest, blue naturally rises as the stubble dries, so
         this rule is not applied in that period.
    The indices of a hazy date are blanked (the series, drop detection and Kc do not use this date).
    Returns the flagged dates."""
    flagged = []
    ok = [o for o in obs if o.usable]
    for o in ok:
        reason = None
        if o.aot is not None and o.aot > max_aot:
            reason = f"AOT {o.aot:.2f}"
        elif o.blue is not None and o.blue > MAX_BLUE:
            reason = f"kar/kalın pus, mavi {o.blue:.2f}"
        elif o.blue is not None:
            near = [p for p in ok if p is not o and p.blue is not None and p.usable
                    and abs((p.day - o.day).days) <= window]
            vegetated = len(near) >= 2 and float(np.median([p.ndvi for p in near])) > HAZE_VEGETATED_NDVI
            if vegetated:
                rise = o.blue - float(np.median([p.blue for p in near]))
                if rise > max_rise:
                    reason = f"mavi +{rise:.3f}"
        if reason:
            o.hazy = True
            o.note = reason
            o.clear_indices()
            flagged.append(o.day)
    return flagged
