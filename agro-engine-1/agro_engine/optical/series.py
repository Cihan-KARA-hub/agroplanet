"""Field time series: field-median indices and quality information for each date."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import numpy as np

from ..config import (BIOPHYS_LAI_MIN, BIOPHYS_MIN_DOMAIN, BIOPHYS_MIN_RATIO_PIXELS, MAX_AOT, MAX_BLUE_RISE,
                      MIN_VALID, OUTLIER_FILTER)
from .biophys import INPUT_BANDS, compute as compute_biophys
from .cache import Cube
from . import cloudmask
from .indices import haze_metrics, reflectance, scene_indices
from .outliers import flag_outliers
from .quality import flag_haze

INDEX_FIELDS = ("ndvi", "ndmi", "ndvi_p10", "ndvi_p90", "ndre", "ndre_p10", "ndre_p90",
                "lai", "lai_p10", "lai_p90", "ccc", "cwc", "fcover", "fapar", "cab", "cw", "ndyi")


@dataclass
class Observation:
    """A field's summary on one date. On a cloudy or hazy date the indices are None."""
    day: date
    valid_frac: float
    ndvi: float | None = None
    ndmi: float | None = None
    ndvi_p10: float | None = None
    ndvi_p90: float | None = None
    ndre: float | None = None
    ndre_p10: float | None = None
    ndre_p90: float | None = None
    # ESA biophysical model (field median); None if there are no extra bands
    lai: float | None = None        # leaf area index, m²/m²
    lai_p10: float | None = None
    lai_p90: float | None = None
    ccc: float | None = None        # kanopi klorofili, µg/cm² zemin
    cwc: float | None = None        # kanopi suyu, g/cm² zemin
    fcover: float | None = None
    fapar: float | None = None
    cab: float | None = None        # yaprak klorofili (CCC/LAI), µg/cm² yaprak; az yaprakta None
    cw: float | None = None         # yaprak suyu (CWC/LAI), g/cm² yaprak; az yaprakta None
    bio_domain: float | None = None  # fraction of pixels inside the model's domain
    bio_low_confidence: bool = False
    angles_approx: bool = False
    ndyi: float | None = None       # yellowness index (green-blue): canola flowering
    blue: float | None = None
    aot: float | None = None
    hazy: bool = False
    note: str = ""
    outlier: bool = False   # removed as a temporary dip by the time series filter (see outliers.py)

    @property
    def usable(self) -> bool:
        return self.ndvi is not None

    @property
    def ndvi_spread(self) -> float:
        return self.ndvi_p90 - self.ndvi_p10

    def clear_indices(self) -> None:
        for k in INDEX_FIELDS:
            setattr(self, k, None)


def _r(x, nd=4):
    return round(float(x), nd)


def time_series(cube: Cube, mask: np.ndarray, min_valid: float = MIN_VALID,
                haze: bool = True, max_aot: float = MAX_AOT,
                max_rise: float = MAX_BLUE_RISE, latlon: tuple[float, float] | None = None,
                cloud_mask=None, outliers: bool | None = None) -> list[Observation]:
    """For each date, the field median and the 10%–90% spread. The indices of dates whose cloud-free
    pixel fraction is below `min_valid` stay empty. If `haze=True`, hazy
    dates are also blanked (see quality.flag_haze). `cloud_mask`: cloud mask (see cloudmask;
    default if None). `outliers`: after the cloud mask and haze filter, removes temporary dips
    (see outliers.py); config.OUTLIER_FILTER if None.

    If the extra bands exist, the ESA biophysical values are also computed. `latlon`: the field's location, used to compute
    the sun position for old days whose angles are not in the cache."""
    n = int(mask.sum())
    provider = cloudmask.resolve(cloud_mask)
    out = []
    for i, day in enumerate(cube.days):
        bands, off = cube.bands(i), cube.offset(i)
        ix = scene_indices(bands, off, provider)
        v = ix.valid & mask
        frac = float(v.sum()) / n if n else 0.0
        o = Observation(day, round(frac, 2))
        if frac >= min_valid:
            blue, aot = haze_metrics(bands, v, off)
            o.blue = _r(blue) if blue is not None else None
            o.aot = _r(aot, 3) if aot is not None else None
            o.ndvi = _r(np.nanmedian(ix.ndvi[v]))
            o.ndmi = _r(np.nanmedian(ix.ndmi[v]))
            o.ndvi_p10 = _r(np.nanpercentile(ix.ndvi[v], 10))
            o.ndvi_p90 = _r(np.nanpercentile(ix.ndvi[v], 90))
            rv = ix.ndre[v]
            if np.isfinite(rv).any():
                o.ndre = _r(np.nanmedian(rv))
                o.ndre_p10 = _r(np.nanpercentile(rv, 10))
                o.ndre_p90 = _r(np.nanpercentile(rv, 90))
            add_biophysics(o, bands, off, v, cube.day_meta(i), day, latlon)
        out.append(o)
    if haze:
        flag_haze(out, max_aot, max_rise)
    if OUTLIER_FILTER if outliers is None else outliers:
        flag_outliers(out)
    return out


def add_biophysics(o: Observation, bands: dict, off: float, v: np.ndarray, meta, day: date,
                   latlon: tuple[float, float] | None) -> None:
    """Runs the ESA biophysical model on the field's cloud-free pixels and summarises it.

    If at least half of the field's pixels are within the model's domain only those are used;
    otherwise all are used and the result is marked low confidence. Chlorophyll and water per leaf are
    computed pixel by pixel (CCC/LAI, CWC/LAI) and the median is taken; if there are not
    enough leafy pixels (early stage, sparse crop) it is not computed."""
    if not all(b in bands for b in INPUT_BANDS) or not v.any():
        return
    from .angles import for_cached_day
    angles = meta.angles
    if angles is None:
        if latlon is None:
            return
        angles = for_cached_day(day, *latlon)
    refl = {b: reflectance(bands[b], off) for b in INPUT_BANDS}
    bp = compute_biophys(refl, angles, v, meta.platform)
    dom = bp.in_domain & v
    use = dom if dom.sum() >= BIOPHYS_MIN_DOMAIN * v.sum() else v
    lai = bp.lai[use]
    if not np.isfinite(lai).any():
        return
    o.bio_domain = round(float(dom.sum()) / float(v.sum()), 2)
    o.bio_low_confidence = use is v and o.bio_domain < BIOPHYS_MIN_DOMAIN
    o.angles_approx = angles.approximate
    o.lai = _r(np.nanmedian(lai), 3)
    o.lai_p10 = _r(np.nanpercentile(lai, 10), 3)
    o.lai_p90 = _r(np.nanpercentile(lai, 90), 3)
    o.ccc = _r(np.nanmedian(bp.ccc[use]), 2)
    o.cwc = _r(np.nanmedian(bp.cwc[use]), 5)
    o.fcover = _r(np.nanmedian(bp.fcover[use]), 3)
    o.fapar = _r(np.nanmedian(bp.fapar[use]), 3)
    leafy = use & (bp.lai >= BIOPHYS_LAI_MIN)
    if leafy.sum() >= BIOPHYS_MIN_RATIO_PIXELS * use.sum():
        cab = bp.leaf_chlorophyll(BIOPHYS_LAI_MIN)[leafy]
        cw = bp.leaf_water(BIOPHYS_LAI_MIN)[leafy]
        o.cab = _r(np.nanmedian(cab), 2) if np.isfinite(cab).any() else None
        o.cw = _r(np.nanmedian(cw), 5) if np.isfinite(cw).any() else None
    g, b = refl["green"][v], reflectance(bands["blue"], off)[v]
    with np.errstate(invalid="ignore", divide="ignore"):
        ndyi = (g - b) / (g + b)
    if np.isfinite(ndyi).any():
        o.ndyi = _r(np.nanmedian(ndyi))


def hazy_days(obs: list[Observation]) -> set[date]:
    return {o.day for o in obs if o.hazy}


def outlier_days(obs: list[Observation]) -> set[date]:
    return {o.day for o in obs if o.outlier}
