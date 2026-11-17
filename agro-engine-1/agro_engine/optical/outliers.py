"""Time series outlier filter: removes the single-day drops that the cloud mask and
haze filter missed.

Idea: cloud residue (thin cloud, shadow) lowers a date's NDVI but on the next
clear image the series returns to its old level. Real events (hail, harvest, ripening, flood), on the other hand, are
permanent: the observations after the drop also stay low. So an observation is only
  1. clearly below the line drawn between the previous and next clear observation, and
  2. a "dip" where both of its neighbours are at least `min_dip / 2` higher than itself,
counted as an outlier. The second condition prevents the steep slopes of fast green-up and ripening from being
removed by mistake.

The threshold comes from the series' own noise (the MAD of the residuals; excluding the candidate itself and its neighbours) and
the `min_dip` floor.
For two consecutive cloudy days the most pronounced dip is removed first, then the series is re-evaluated.

Limits (deliberate):
  - The last observation of the series cannot be assessed (nothing follows it); the latest observation must be treated as not yet confirmed.
  - It is not assessed if its neighbour on either side is further than `max_gap` days away.
  - A real drop that lasts a single observation and recovers immediately (a short flood) cannot be told apart from cloud
    and is removed.
The decision is based on NDVI only; all indices of a flagged observation are blanked.
"""
from __future__ import annotations

from datetime import date

import numpy as np

from ..config import OUTLIER_MAX_GAP_DAYS, OUTLIER_MIN_DIP, OUTLIER_SIGMA_MIN, OUTLIER_Z


def _residuals(pts: list, max_gap: int) -> list[tuple]:
    """For every interior observation (order, observation, residual relative to the line between neighbours, by how much it is at least
    lower than the neighbours, by how much it is at least higher than the neighbours)."""
    out = []
    for i in range(1, len(pts) - 1):
        a, o, b = pts[i - 1], pts[i], pts[i + 1]
        g0, g1 = (o.day - a.day).days, (b.day - o.day).days
        if g0 > max_gap or g1 > max_gap:
            continue
        expected = a.ndvi + g0 / (g0 + g1) * (b.ndvi - a.ndvi)
        out.append((i, o, o.ndvi - expected,
                    min(a.ndvi, b.ndvi) - o.ndvi, o.ndvi - max(a.ndvi, b.ndvi)))
    return out


def _sigma(residuals: list[float], sigma_min: float) -> float:
    if len(residuals) < 5:
        return sigma_min
    r = np.asarray(residuals)
    return max(1.4826 * float(np.median(np.abs(r - np.median(r)))), sigma_min)


def flag_outliers(obs: list, min_dip: float = OUTLIER_MIN_DIP, z: float = OUTLIER_Z,
                  sigma_min: float = OUTLIER_SIGMA_MIN, max_gap: int = OUTLIER_MAX_GAP_DAYS,
                  side: str = "low") -> list[date]:
    """Flags temporary dips (and peaks too if `side="both"`) in the NDVI series and blanks their indices.
    Returns the flagged dates."""
    flagged: list[date] = []
    while True:
        pts = sorted((o for o in obs if o.usable), key=lambda o: o.day)
        res = _residuals(pts, max_gap)
        if not res:
            break
        cand = []
        for i, o, r, below, above in res:
            # A dip corrupts its own residual and the residuals of its two neighbours; when computing the noise
            # exclude these three, otherwise the dip raises its own threshold and hides.
            noise = _sigma([rj for j, _, rj, _, _ in res if abs(j - i) > 1], sigma_min)
            limit = max(min_dip, z * noise)
            if ((r <= -limit and below >= min_dip / 2)
                    or (side == "both" and r >= limit and above >= min_dip / 2)):
                cand.append((abs(r), o, r))
        if not cand:
            break
        _, worst, r = max(cand, key=lambda c: c[0])
        worst.outlier = True
        worst.note = f"aykırı değer: NDVI komşu günlere göre {r:+.2f}"
        worst.clear_indices()
        flagged.append(worst.day)
    return sorted(flagged)
