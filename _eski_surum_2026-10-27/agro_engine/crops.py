"""Ürün parametreleri ve FAO-56 tek katsayılı Kc eğrisi.

Değerler FAO-56 Tablo 11 (dönem uzunlukları), Tablo 12 (Kc) ve Tablo 22
(kök derinliği, p) içindeki Akdeniz / genel değerlerden alınmıştır.
Yerel ekim tarihi, çeşit ve iklime göre mutlaka kalibre edilmelidir;
dönem uzunlukları komut satırından (--stages) değiştirilebilir ve Faz 2'de
uydu NDVI'ı ile tarla bazında düzeltilecek.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date


@dataclass(frozen=True)
class Crop:
    name: str
    kc_ini: float
    kc_mid: float
    kc_end: float
    l_ini: int   # gün
    l_dev: int
    l_mid: int
    l_late: int
    zr_min: float  # m, ekimde efektif kök derinliği
    zr_max: float  # m
    p: float       # kolay alınabilir su oranı (ETc = 5 mm/gün için)
    height_m: float
    ky: float      # verim tepki katsayısı (FAO-33), sezon toplamı; yaklaşık
    # Son dönemin (olgunlaşma) ne kadarı geçince sulama kesilir.
    # 0 = olgunlaşma başında kes, 1 = hasada kadar sula.
    cutoff_frac_late: float = 0.4
    note: str = ""

    @property
    def season_length(self) -> int:
        return self.l_ini + self.l_dev + self.l_mid + self.l_late

    @property
    def irrigation_cutoff_dap(self) -> int:
        """Bu günden sonra sulama önerilmez (fizyolojik olgunluğa yaklaşma)."""
        return self.l_ini + self.l_dev + self.l_mid + round(self.cutoff_frac_late * self.l_late)

    def with_stages(self, l_ini: int, l_dev: int, l_mid: int, l_late: int) -> "Crop":
        return replace(self, l_ini=l_ini, l_dev=l_dev, l_mid=l_mid, l_late=l_late)


CROPS: dict[str, Crop] = {
    # Ayçiçeği, Akdeniz: 25/35/45/25 gün; Kc 0.35 / 1.0-1.15 / 0.35
    "aycicegi": Crop("Ayçiçeği", 0.35, 1.05, 0.35, 25, 35, 45, 25,
                     zr_min=0.20, zr_max=1.20, p=0.45, height_m=2.0, ky=0.95,
                     cutoff_frac_late=0.3,
                     note="Çiçeklenme ve tane dolumu suya en hassas dönem."),
    # Dane mısır: 30/40/50/30 gün; Kc 0.30 / 1.20 / 0.35 (kuru hasat)
    "misir": Crop("Dane mısır", 0.30, 1.20, 0.35, 30, 40, 50, 30,
                  zr_min=0.20, zr_max=1.20, p=0.55, height_m=2.0, ky=1.25,
                  cutoff_frac_late=0.4,
                  note="Tepe püskülü-koçan püskülü dönemindeki susuzluk verimi en çok düşürür."),
    # Kuru soğan (tohumdan), Akdeniz ilkbahar: 15/25/70/40 gün; Kc 0.70 / 1.05 / 0.75
    "sogan": Crop("Kuru soğan", 0.70, 1.05, 0.75, 15, 25, 70, 40,
                  zr_min=0.15, zr_max=0.45, p=0.30, height_m=0.4, ky=1.1,
                  cutoff_frac_late=0.5,
                  note="Sığ köklü ve strese duyarlı: sık ve az sulama ister; "
                       "hasattan 2-3 hafta önce sulama kesilir."),
    # Kışlık buğday, Orta Akdeniz (Kasım ekimi): 30/140/40/30 gün; Kc 0.70 / 1.15 / 0.25
    "bugday": Crop("Kışlık buğday", 0.70, 1.15, 0.25, 30, 140, 40, 30,
                   zr_min=0.20, zr_max=1.50, p=0.55, height_m=1.0, ky=1.05,
                   cutoff_frac_late=0.2,
                   note="Kış dönemi dahil; sapa kalkma, başaklanma ve çiçeklenme kritik. "
                        "Sert kışlarda Kc_ini donmuş toprakta ~0.4'e düşer."),
    # Kışlık arpa: FAO-56'da kışlık arpa için ayrı satır yok; kışlık buğdaya göre
    # biraz kısa, ilkbahar arpasının Kc değerleriyle (1.15 / 0.25) yaklaşım.
    "arpa": Crop("Kışlık arpa", 0.70, 1.15, 0.25, 30, 130, 35, 25,
                 zr_min=0.20, zr_max=1.40, p=0.55, height_m=1.0, ky=1.0,
                 cutoff_frac_late=0.2,
                 note="Buğdaydan genelde 1-2 hafta erken olgunlaşır. Dönem uzunlukları "
                      "yerel çeşide göre --stages ile ayarlanmalı."),
}


def kc_mid_climate_adjusted(crop: Crop, u2: float, rh_min: float) -> float:
    """Kc_mid'i rüzgar ve minimum neme göre düzeltir (FAO-56 Denk. 62).

    Tablo değerleri RHmin ≈ %45, u2 ≈ 2 m/s için verilmiştir.
    """
    return crop.kc_mid + (0.04 * (u2 - 2) - 0.004 * (rh_min - 45)) * (crop.height_m / 3) ** 0.3


def days_after_planting(day: date, planting: date) -> int:
    return (day - planting).days


def kc_on_day(crop: Crop, dap: int, kc_mid: float | None = None) -> float:
    """Ekimden sonraki gün (dap) için Kc; sezon dışında 0 döner."""
    mid = crop.kc_mid if kc_mid is None else kc_mid
    if dap < 0 or dap >= crop.season_length:
        return 0.0
    a = crop.l_ini
    b = a + crop.l_dev
    c = b + crop.l_mid
    if dap < a:
        return crop.kc_ini
    if dap < b:
        return crop.kc_ini + (dap - a) / crop.l_dev * (mid - crop.kc_ini)
    if dap < c:
        return mid
    return mid + (dap - c) / crop.l_late * (crop.kc_end - mid)


def root_depth_on_day(crop: Crop, dap: int) -> float:
    """Kök derinliği: ekimden orta döneme kadar doğrusal artar, sonra sabit."""
    if dap <= 0:
        return crop.zr_min
    full = crop.l_ini + crop.l_dev
    if dap >= full:
        return crop.zr_max
    return crop.zr_min + dap / full * (crop.zr_max - crop.zr_min)
