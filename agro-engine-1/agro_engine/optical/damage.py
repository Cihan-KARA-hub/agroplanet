"""Before / after NDVI comparison of an event (hail, flood, frost damage)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np

from .cache import Cube
from .indices import scene_indices


@dataclass
class SceneChoice:
    day: date
    gap_days: int
    ndvi: np.ndarray
    valid: np.ndarray
    valid_frac: float


def _choice(cube: Cube, i: int, mask, gap: int) -> SceneChoice:
    ix = scene_indices(cube.bands(i), cube.offset(i))
    n = int(mask.sum())
    frac = float((ix.valid & mask).sum()) / n if n else 0.0
    return SceneChoice(cube.days[i], gap, ix.ndvi, ix.valid, frac)


def best_scene(cube: Cube, mask, target: date, after: bool, window: int, min_valid: float,
               exclude=()) -> SceneChoice | None:
    """The nearest sufficiently cloud-free scene before (after=False) or after the event."""
    best = None
    for i, day in enumerate(cube.days):
        if day in exclude:
            continue
        gap = (day - target).days
        if (after and not (0 < gap <= window)) or (not after and not (-window <= gap < 0)):
            continue
        c = _choice(cube, i, mask, gap)
        if c.valid_frac < min_valid:
            continue
        if best is None or abs(gap) < abs(best.gap_days):
            best = c
    return best


def scene_on(cube: Cube, mask, day: date) -> SceneChoice | None:
    if day in cube.days:
        return _choice(cube, cube.days.index(day), mask, 0)
    return None


@dataclass
class DamageStats:
    pixels: int
    ndvi_before: float = float("nan")
    ndvi_after: float = float("nan")
    median_change: float = float("nan")
    frac_drop_010: float = 0.0     # fraction of the area where NDVI dropped by more than 0.10
    frac_drop_020: float = 0.0


def damage_stats(before_ndvi, after_ndvi, ok_mask) -> DamageStats:
    d = after_ndvi - before_ndvi
    vals = d[ok_mask]
    if vals.size == 0:
        return DamageStats(0)
    return DamageStats(
        pixels=int(vals.size),
        ndvi_before=float(np.nanmedian(before_ndvi[ok_mask])),
        ndvi_after=float(np.nanmedian(after_ndvi[ok_mask])),
        median_change=float(np.nanmedian(vals)),
        frac_drop_010=float(np.mean(vals < -0.10)),
        frac_drop_020=float(np.mean(vals < -0.20)),
    )
