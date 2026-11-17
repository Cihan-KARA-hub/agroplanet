"""Reflectance and indices from band arrays.

NDVI = (NIR - red) / (NIR + red)            greenness
NDMI = (NIR - SWIR) / (NIR + SWIR)                  bitkideki su
NDRE = (NIR - red edge) / (NIR + red edge) chlorophyll; saturates less than NDVI in dense vegetation
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import cloudmask


def reflectance(arr, offset_dn: float):
    a = np.asarray(arr, dtype="float32").copy()
    a[a <= 0] = np.nan  # 0 = veri yok
    return (a + offset_dn) / 10000.0


def _ratio(a, b):
    with np.errstate(invalid="ignore", divide="ignore"):
        return (a - b) / (a + b)


@dataclass
class SceneIndices:
    ndvi: np.ndarray
    ndmi: np.ndarray
    ndre: np.ndarray    # if the band is missing (old cache) everything is NaN
    valid: np.ndarray   # cloud-free pixel for which NDVI can be computed

    @property
    def has_ndre(self) -> bool:
        return bool(np.isfinite(self.ndre).any())


def scene_indices(bands: dict, offset_dn: float,
                  mask: "cloudmask.CloudMaskProvider | str | None" = None) -> SceneIndices:
    """`mask`: cloud mask provider or string ("scl+fmask4"); if None the default
    (config.CLOUD_MASK or --maske)."""
    red, nir, swir = (reflectance(bands[b], offset_dn) for b in ("red", "nir", "swir16"))
    ndvi = _ratio(nir, red)
    ndmi = _ratio(nir, swir)
    if "rededge1" in bands:
        ndre = _ratio(nir, reflectance(bands["rededge1"], offset_dn))
    else:
        ndre = np.full(np.shape(bands["red"]), np.nan, dtype="float32")
    valid = cloudmask.resolve(mask).clear(bands) & np.isfinite(ndvi)
    return SceneIndices(ndvi, ndmi, ndre, valid)


def haze_metrics(bands: dict, v: np.ndarray, offset_dn: float):
    """(field median blue reflectance, field median AOT); None if the band is missing."""
    blue = aot = None
    if "blue" in bands and v.any():
        b = reflectance(bands["blue"], offset_dn)[v]
        if np.isfinite(b).any():
            blue = float(np.nanmedian(b))
    if "aot" in bands and v.any():
        a = np.asarray(bands["aot"], dtype="float32")[v]
        a = a[a > 0]
        if a.size:
            aot = float(np.median(a)) / 1000.0  # L2A AOT scale is 1/1000
    return blue, aot
