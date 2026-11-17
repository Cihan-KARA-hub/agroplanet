"""Değiştirilebilir bulut maskesi: hangi piksellerin "temiz" sayılacağına tek yerden karar verilir.

Sağlayıcılar (hepsi aynı arayüz: `clear(bands) -> bool dizisi`, True = kullanılabilir piksel):

  scl         Sentinel-2 L2A sahne sınıflaması (SCL). Şu anki varsayılan; ek bant gerekmez.
  fmask4      Fmask 4 çıktısı. Fmask L1C sahnesinde ayrıca çalıştırılır; sınıf bandı
              önbellekte "fmask" adıyla bulunmalı (bkz. cache.attach_band).
  cloudscore  Google CloudScore+ `cs_cdf` bandı (0-1, yüksek = temiz). Önbellekte
              "cs_cdf" adıyla bulunmalı.

Birleştirme ve ayar tek bir metinle yapılır (config.CLOUD_MASK ya da komut satırında --maske):

  "scl"                 yalnızca SCL
  "scl+fmask4"          ikisi de temiz demeli (tutucu: bulutu kaçırmak, fazla maskelemekten
                        zararlıdır; kaçan bulut bütün yansıma serisini bozar)
  "scl:d1"              SCL'nin maskelediği bölgeyi 1 piksel (10 m) genişlet
  "scl+fmask4+cloudscore"  config.CLOUD_MASK_COMBINE = "majority" ile çoğunluk oyu

Hangi sağlayıcının hangi bölgede daha iyi olduğunu literatür kesin söylemiyor; seçim, o bölgede
elle etiketlenmiş birkaç görüntüyle ölçülerek yapılmalı.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np

from ..config import CLOUD_MASK, CLOUD_MASK_COMBINE, CLOUD_SCORE_CLEAR, FMASK_CLEAR, VALID_SCL
from ..errors import AgroError


class MaskUnavailable(AgroError):
    """Seçilen maske için gereken bant önbellekte yok."""


class CloudMaskProvider(ABC):
    spec: str = ""

    @abstractmethod
    def clear(self, bands: dict) -> np.ndarray:
        """Bir günün bant dizilerinden bulutsuz-gölgesiz piksel maskesi (True = temiz)."""

    def __repr__(self) -> str:
        return f"<CloudMask {self.spec}>"


class SclMask(CloudMaskProvider):
    """L2A SCL: bitki örtüsü (4) ve çıplak toprak (5) temiz; bulut, gölge, kar, su atılır."""
    spec = "scl"

    def __init__(self, valid=VALID_SCL):
        self.valid = tuple(valid)

    def clear(self, bands: dict) -> np.ndarray:
        if "scl" not in bands:
            raise MaskUnavailable("SCL bandı önbellekte yok.")
        return np.isin(bands["scl"], self.valid)


class Fmask4Mask(CloudMaskProvider):
    """Fmask 4 sınıfları: 0 temiz kara, 1 su, 2 bulut gölgesi, 3 kar, 4 bulut, 255 veri yok.
    Yalnızca `clear_classes` içindekiler temiz sayılır."""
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
    """CloudScore+ cs_cdf: eşiğin üstü temiz. 0,60 Google örneğindeki başlangıç değeridir;
    bölgeye göre kalibre edilmeli (config.CLOUD_SCORE_CLEAR)."""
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
    """Maskelenen (True) bölgeyi `px` piksel yarıçapında diske göre genişletir."""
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
    """Başka bir sağlayıcının maskelediği bölgeyi `px` piksel genişletir. Bulut kenarındaki ince
    bulut ve gölge kalıntısını azaltır; fazla maskeleme pahasına kaçırmayı düşürür."""

    def __init__(self, inner: CloudMaskProvider, px: int):
        self.inner, self.px = inner, int(px)
        self.spec = f"{inner.spec}:d{self.px}"

    def clear(self, bands: dict) -> np.ndarray:
        return ~grow(~self.inner.clear(bands), self.px)


class Combined(CloudMaskProvider):
    """Birkaç sağlayıcıyı birleştirir. "all": hepsi temiz demeli. "majority": çoğunluk temiz demeli
    (en az 3 sağlayıcı). Topluluk (ensemble) yaklaşımı tek algoritmadan genelde biraz iyidir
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
    """"scl", "scl:d1", "scl+fmask4" gibi bir metinden sağlayıcı kurar."""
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
    """Bu işlem boyunca varsayılan maskeyi değiştirir (komut satırı --maske). None: config'e dön."""
    if spec:
        parse(spec)  # hatalı metni hemen yakala
    global _default
    _default = spec or None


def default_provider() -> CloudMaskProvider:
    return parse(_default or CLOUD_MASK)


def resolve(mask: "CloudMaskProvider | str | None") -> CloudMaskProvider:
    if mask is None:
        return default_provider()
    return parse(mask) if isinstance(mask, str) else mask
