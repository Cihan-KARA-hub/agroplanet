"""Swappable cloud mask: which pixels count as "clear" is decided in a single place.

Providers (all with the same interface: `clear(bands) -> bool array`, True = usable pixel):

  scl         Sentinel-2 L2A scene classification (SCL). The current default; no extra band needed.
  fmask4      Fmask 4 output. Fmask is run separately on the L1C scene; the class band
              must be in the cache under the name "fmask" (see cache.attach_band).
  cloudscore  Google CloudScore+ `cs_cdf` band (0-1, high = clear). Must be in the cache
              under the name "cs_cdf".

Combining and configuration is done with a single string (config.CLOUD_MASK or --maske on the command line):

  "scl"                 SCL only
  "scl+fmask4"          both must say clear (conservative: missing a cloud is
                        worse than over-masking; a missed cloud corrupts the whole reflectance series)
  "scl:d1"              dilate the area SCL masks by 1 pixel (10 m)
  "scl+fmask4+cloudscore"  majority vote with config.CLOUD_MASK_COMBINE = "majority"

The literature does not say definitively which provider is better in which region; the choice should be made by measuring
with a few hand-labelled images from that region.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np

from ..config import CLOUD_MASK, CLOUD_MASK_COMBINE, CLOUD_SCORE_CLEAR, FMASK_CLEAR, VALID_SCL
from ..errors import AgroError


class MaskUnavailable(AgroError):
    """The band needed for the selected mask is not in the cache."""


class CloudMaskProvider(ABC):
    spec: str = ""

    @abstractmethod
    def clear(self, bands: dict) -> np.ndarray:
        """Cloud-free, shadow-free pixel mask from a day's band arrays (True = clear)."""

    def __repr__(self) -> str:
        return f"<CloudMask {self.spec}>"


class SclMask(CloudMaskProvider):
    """L2A SCL: vegetation (4) and bare soil (5) are clear; cloud, shadow, snow and water are discarded."""
    spec = "scl"

    def __init__(self, valid=VALID_SCL):
        self.valid = tuple(valid)

    def clear(self, bands: dict) -> np.ndarray:
        if "scl" not in bands:
            raise MaskUnavailable("SCL bandı önbellekte yok.")
        return np.isin(bands["scl"], self.valid)


class Fmask4Mask(CloudMaskProvider):
    """Fmask 4 classes: 0 clear land, 1 water, 2 cloud shadow, 3 snow, 4 cloud, 255 no data.
    Only those in `clear_classes` count as clear."""
    spec = "fmask4"

    def __init__(self, clear_classes=FMASK_CLEAR):
        self.clear_classes = tuple(clear_classes)

    def clear(self, bands: dict) -> np.ndarray:
        if "fmask" not in bands:
            raise MaskUnavailable(
                "Fmask 4 bandı önbellekte yok. Fmask 4'ü L1C sahnesi için çalıştırıp sınıf "
                "rasterını günün önbellek dosyasına 'fmask' adıyla ekle (optical.cache.attach_band).")
        return np.isin(bands["fmask"], self.clear_classes)


class CloudScoreMask(CloudMaskProvider):
    """CloudScore+ cs_cdf: above the threshold is clear. 0.60 is the starting value from Google's example;
    it should be calibrated per region (config.CLOUD_SCORE_CLEAR)."""
    spec = "cloudscore"

    def __init__(self, threshold: float = CLOUD_SCORE_CLEAR):
        self.threshold = float(threshold)

    def clear(self, bands: dict) -> np.ndarray:
        if "cs_cdf" not in bands:
            raise MaskUnavailable(
                "CloudScore+ bandı önbellekte yok. 'cs_cdf' bandını (0-1) günün önbellek "
                "dosyasına ekle (optical.cache.attach_band).")
        cs = np.asarray(bands["cs_cdf"], dtype="float32")
        with np.errstate(invalid="ignore"):
            return np.isfinite(cs) & (cs >= self.threshold)


def grow(bad: np.ndarray, px: int) -> np.ndarray:
    """Dilates the masked (True) area by a disk of radius `px` pixels."""
    out = bad.copy()
    h, w = bad.shape
    for dy in range(-px, px + 1):
        for dx in range(-px, px + 1):
            if (dy == 0 and dx == 0) or dy * dy + dx * dx > px * px:
                continue
            dst_y, src_y = slice(max(dy, 0), h + min(dy, 0)), slice(max(-dy, 0), h + min(-dy, 0))
            dst_x, src_x = slice(max(dx, 0), w + min(dx, 0)), slice(max(-dx, 0), w + min(-dx, 0))
            out[dst_y, dst_x] |= bad[src_y, src_x]
    return out


class Dilated(CloudMaskProvider):
    """Dilates the area masked by another provider by `px` pixels. It reduces thin cloud and shadow
    residue at cloud edges; it lowers misses at the cost of over-masking."""

    def __init__(self, inner: CloudMaskProvider, px: int):
        self.inner, self.px = inner, int(px)
        self.spec = f"{inner.spec}:d{self.px}"

    def clear(self, bands: dict) -> np.ndarray:
        return ~grow(~self.inner.clear(bands), self.px)


class Combined(CloudMaskProvider):
    """Combines several providers. "all": all must say clear. "majority": the majority must say clear
    (at least 3 providers). An ensemble approach is usually slightly better than a single algorithm
    (Tarrio ve ark. 2020)."""

    def __init__(self, parts: list[CloudMaskProvider], mode: str = "all"):
        if mode not in ("all", "majority"):
            raise AgroError(f"Bilinmeyen birleştirme kipi: '{mode}' (all ya da majority).")
        if mode == "majority" and len(parts) < 3:
            raise AgroError("'majority' için en az 3 bulut maskesi gerekir.")
        self.parts, self.mode = parts, mode
        self.spec = "+".join(p.spec for p in parts)

    def clear(self, bands: dict) -> np.ndarray:
        votes = [p.clear(bands) for p in self.parts]
        if self.mode == "all":
            return np.logical_and.reduce(votes)
        return np.sum(votes, axis=0) * 2 > len(votes)


_FACTORY = {"scl": SclMask, "fmask4": Fmask4Mask, "cloudscore": CloudScoreMask}


def parse(spec: str, combine: str | None = None) -> CloudMaskProvider:
    """Builds a provider from a string such as "scl", "scl:d1", "scl+fmask4"."""
    parts = []
    for token in spec.split("+"):
        name, _, opt = token.strip().lower().partition(":")
        if name not in _FACTORY:
            raise AgroError(f"Bilinmeyen bulut maskesi: '{name}'. Seçenekler: {', '.join(_FACTORY)}.")
        provider = _FACTORY[name]()
        if opt:
            if not (opt.startswith("d") and opt[1:].isdigit()):
                raise AgroError(f"Bulut maskesi seçeneği anlaşılmadı: '{token}' (örnek: scl:d1).")
            if int(opt[1:]) > 0:
                provider = Dilated(provider, int(opt[1:]))
        parts.append(provider)
    return parts[0] if len(parts) == 1 else Combined(parts, combine or CLOUD_MASK_COMBINE)


_default: str | None = None


def set_default(spec: str | None) -> None:
    """Changes the default mask for the duration of this operation (command line --maske). None: go back to config."""
    if spec:
        parse(spec)  # catch the faulty string immediately
    global _default
    _default = spec or None


def default_provider() -> CloudMaskProvider:
    return parse(_default or CLOUD_MASK)


def resolve(mask: "CloudMaskProvider | str | None") -> CloudMaskProvider:
    if mask is None:
        return default_provider()
    return parse(mask) if isinstance(mask, str) else mask
