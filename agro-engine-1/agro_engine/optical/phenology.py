"""Per-pixel phenology: green-up, peak and yellowing day for each 10 m pixel."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np

from ..config import PHENO_DIP, PHENO_FRACTION, PHENO_MIN_AMPLITUDE, PHENO_MIN_OBS
from .cache import Cube
from .indices import scene_indices

PHASES = ("yeşerme", "zirve", "sararma")


def _crossing(t, y, i_from, step, thr):
    """Starting from i_from and moving in direction step, finds the first interval where y falls below thr,
    and computes the crossing day linearly. NaN if not found."""
    i = i_from
    while 0 <= i + step < len(y):
        j = i + step
        if y[j] < thr:
            return t[i] + (t[j] - t[i]) * (y[i] - thr) / (y[i] - y[j])
        i = j
    return np.nan


def pixel_phenology(t, y, frac: float = PHENO_FRACTION, min_obs: int = PHENO_MIN_OBS,
                    dip: float = PHENO_DIP):
    """The (green-up, peak, yellowing) days (ordinal, float) from a single pixel's NDVI series.
    Green-up: the moment, going back from the peak, that NDVI falls below the `frac` level between the baseline and the peak.
    Yellowing: the first moment after the peak that it falls below the same level.
    Single observations that are lower by `dip` than both neighbours (cloud residue) are discarded."""
    t, y = np.asarray(t, float), np.asarray(y, float)
    if len(y) >= 3:
        keep = np.ones(len(y), bool)
        for k in range(1, len(y) - 1):
            if y[k] < y[k - 1] - dip and y[k] < y[k + 1] - dip:
                keep[k] = False
        t, y = t[keep], y[keep]
    if len(y) < min_obs:
        return np.nan, np.nan, np.nan
    ys = y.copy()  # 3-point moving median: so that a single noisy observation does not determine the peak
    for k in range(1, len(y) - 1):
        ys[k] = np.median(y[k - 1:k + 2])
    ip = int(np.argmax(ys))
    peak = ys[ip]
    base0 = ys[:ip + 1].min()
    base1 = ys[ip:].min()
    up = sen = np.nan
    if peak - base0 > PHENO_MIN_AMPLITUDE:
        up = _crossing(t, ys, ip, -1, base0 + frac * (peak - base0))
    if peak - base1 > PHENO_MIN_AMPLITUDE:
        sen = _crossing(t, ys, ip, +1, base1 + frac * (peak - base1))
    return up, t[ip], sen


def phenology_maps(cube: Cube, mask, exclude=()) -> np.ndarray:
    """(3, H, W) array: green-up, peak, yellowing day (ordinal) for each pixel inside the field."""
    days, stack, valid = [], [], []
    for i, d in enumerate(cube.days):
        if d in exclude:
            continue
        ix = scene_indices(cube.bands(i), cube.offset(i))
        if not (ix.valid & mask).any():
            continue
        days.append(d.toordinal()); stack.append(ix.ndvi); valid.append(ix.valid)
    t = np.array(days, float)
    stack, valid = np.array(stack), np.array(valid)
    out = np.full((3,) + mask.shape, np.nan)
    for r, c in zip(*np.where(mask)):
        ok = valid[:, r, c] & np.isfinite(stack[:, r, c])
        out[:, r, c] = pixel_phenology(t[ok], stack[ok, r, c])
    return out


@dataclass
class PhenologySummary:
    pixels: int
    medians: list[float]            # ordinal day, in PHASES order (NaN = not found)
    found_frac: list[float]
    early_frac: float | None = None  # area whose yellowing is `threshold` days earlier than the median
    late_frac: float | None = None
    sen_p10_days: float | None = None
    sen_p90_days: float | None = None
    green_median_days: float | None = None
    green_p10_days: float | None = None
    green_p90_days: float | None = None


def summarise(ph: np.ndarray, mask, threshold_days: float = 5) -> PhenologySummary:
    n = int(mask.sum())
    med = [float(np.nanmedian(ph[k][mask])) if np.isfinite(ph[k][mask]).any() else np.nan
           for k in range(3)]
    found = [float(np.isfinite(ph[k][mask]).sum()) / n for k in range(3)]
    s = PhenologySummary(n, med, found)
    if np.isfinite(med[2]):
        dev = (ph[2] - med[2])[mask]
        dev = dev[np.isfinite(dev)]
        s.early_frac = float((dev <= -threshold_days).mean())
        s.late_frac = float((dev >= threshold_days).mean())
        p10, p90 = np.percentile(dev, [10, 90])
        s.sen_p10_days, s.sen_p90_days = float(p10), float(p90)
    green = (ph[2] - ph[0])[mask]
    green = green[np.isfinite(green)]
    if green.size:
        s.green_median_days = float(np.median(green))
        s.green_p10_days, s.green_p90_days = (float(x) for x in np.percentile(green, [10, 90]))
    return s


def ordinal_to_date(x) -> date | None:
    return date.fromordinal(int(round(x))) if np.isfinite(x) else None
