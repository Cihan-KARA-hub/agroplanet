"""Ürün parametreleri ve FAO-56 tek katsayılı Kc eğrisi.

Değerler FAO-56 Tablo 11 (dönem uzunlukları), Tablo 12 (tek katsayı Kc), Tablo 17
(çift katsayı Kcb) ve Tablo 22 (kök derinliği, p) içindeki Akdeniz / genel
değerlerden alınmıştır. Su dengesi çift katsayılı yöntemle (Kcb + Ke) çalışır; tek
katsayılı Kc yalnızca karşılaştırma ve eski çıktılar için durur.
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
    # Çift katsayılı yöntemin temel bitki katsayıları (FAO-56 Tablo 17): yalnızca bitkinin
    # terlemesi; topraktan buharlaşma Ke ile ayrıca hesaplanır.
    kcb_ini: float
    kcb_mid: float
    kcb_end: float
    zr_min: float  # m, ekimde efektif kök derinliği
    zr_max: float  # m
    p: float       # kolay alınabilir su oranı (ETc = 5 mm/gün için)
    height_m: float
    ky: float      # verim tepki katsayısı (FAO-33), sezon toplamı; yaklaşık
    # Son dönemin (olgunlaşma) ne kadarı geçince sulama kesilir.
    # 0 = olgunlaşma başında kes, 1 = hasada kadar sula.
    cutoff_frac_late: float = 0.4
    note: str = ""
    # Uydu yorumu için ürüne özel özellikler.
    # Yaprak duruşu: "dik" (tahıllar) | "orta" | "yatay" (ayçiçeği, kanola). ESA'nın genel
    # biyofiziksel ağı ortalama bir duruş varsayar; yatay yapraklı üründe yaprak alanını,
    # dik yapraklıda klorofili daha büyük hata payıyla tahmin eder.
    leaf_angle: str = "orta"
    # Yansımanın bitki dışı bir nedenle değiştiği, uyarı verilmeyecek dönemler:
    # "ciceklenme" (kanolanın sarı çiçekleri, NDYI ile tespit), "puskul" (mısır),
    # "tabla" (ayçiçeği). Kodlar analysis/assessment.py'de.
    caution: tuple[str, ...] = ()

    @property
    def season_length(self) -> int:
        return self.l_ini + self.l_dev + self.l_mid + self.l_late

    @property
    def irrigation_cutoff_dap(self) -> int:
        """Bu günden sonra sulama önerilmez (fizyolojik olgunluğa yaklaşma)."""
        return self.l_ini + self.l_dev + self.l_mid + round(self.cutoff_frac_late * self.l_late)

    def with_stages(self, l_ini: int, l_dev: int, l_mid: int, l_late: int) -> "Crop":
        return replace(self, l_ini=l_ini, l_dev=l_dev, l_mid=l_mid, l_late=l_late)

    def fitted_to(self, season_days: int) -> "Crop":
        """Dönem uzunluklarını gerçek sezon uzunluğuna (ekimden hasada) orantılı ölçekler.

        Tablo "ortalama" bir sezon varsayar (kışlık buğday 240 gün). Hasat tarihi
        bilindiğinde onu kullanmazsak Kc hasattan önce sıfıra düşer ya da hasattan
        sonra da bitki su çekiyor sayılır. Orantılı ölçekleme kaba ama tutarlıdır;
        çeşit ve bölgeye göre kesin uzunluklar biliniyorsa `with_stages` kullanılmalı.
        """
        if season_days <= 0 or season_days == self.season_length:
            return self
        lengths = [self.l_ini, self.l_dev, self.l_mid, self.l_late]
        scaled = [max(1, round(x * season_days / self.season_length)) for x in lengths]
        scaled[2] += season_days - sum(scaled)  # yuvarlama farkı orta döneme
        return self.with_stages(*scaled)


CROPS: dict[str, Crop] = {
    # Ayçiçeği, Akdeniz: 25/35/45/25 gün; Kc 0.35 / 1.0-1.15 / 0.35
    "aycicegi": Crop("Ayçiçeği", 0.35, 1.05, 0.35, 25, 35, 45, 25, 0.15, 1.00, 0.25,
                     zr_min=0.20, zr_max=1.20, p=0.45, height_m=2.0, ky=0.95,
                     cutoff_frac_late=0.3,
                     note="Çiçeklenme ve tane dolumu suya en hassas dönem.",
                     leaf_angle="yatay", caution=("tabla",)),
    # Dane mısır: 30/40/50/30 gün; Kc 0.30 / 1.20 / 0.35, Kcb 0.15 / 1.15 / 0.15 (tarlada kuruyup hasat)
    "misir": Crop("Dane mısır", 0.30, 1.20, 0.35, 30, 40, 50, 30, 0.15, 1.15, 0.15,
                  zr_min=0.20, zr_max=1.20, p=0.55, height_m=2.0, ky=1.25,
                  cutoff_frac_late=0.4,
                  note="Tepe püskülü-koçan püskülü dönemindeki susuzluk verimi en çok düşürür.",
                  leaf_angle="orta", caution=("puskul",)),
    # Kuru soğan (tohumdan), Akdeniz ilkbahar: 15/25/70/40 gün; Kc 0.70 / 1.05 / 0.75
    "sogan": Crop("Kuru soğan", 0.70, 1.05, 0.75, 15, 25, 70, 40, 0.15, 0.95, 0.65,
                  zr_min=0.15, zr_max=0.45, p=0.30, height_m=0.4, ky=1.1,
                  cutoff_frac_late=0.5,
                  note="Sığ köklü ve strese duyarlı: sık ve az sulama ister; "
                       "hasattan 2-3 hafta önce sulama kesilir.",
                  leaf_angle="dik"),
    # Kışlık buğday, Orta Akdeniz (Kasım ekimi): 30/140/40/30 gün; Kc 0.70 / 1.15 / 0.25
    "bugday": Crop("Kışlık buğday", 0.70, 1.15, 0.25, 30, 140, 40, 30, 0.15, 1.10, 0.15,
                   zr_min=0.20, zr_max=1.50, p=0.55, height_m=1.0, ky=1.05,
                   cutoff_frac_late=0.2,
                   note="Kış dönemi dahil; sapa kalkma, başaklanma ve çiçeklenme kritik. "
                        "Sert kışlarda Kc_ini donmuş toprakta ~0.4'e düşer.",
                   leaf_angle="dik"),
    # Kışlık arpa: FAO-56'da kışlık arpa için ayrı satır yok; kışlık buğdaya göre
    # biraz kısa, ilkbahar arpasının Kc değerleriyle (1.15 / 0.25) yaklaşım.
    "arpa": Crop("Kışlık arpa", 0.70, 1.15, 0.25, 30, 130, 35, 25, 0.15, 1.10, 0.15,
                 zr_min=0.20, zr_max=1.40, p=0.55, height_m=1.0, ky=1.0,
                 cutoff_frac_late=0.2,
                 note="Buğdaydan genelde 1-2 hafta erken olgunlaşır. Dönem uzunlukları "
                      "yerel çeşide göre --stages ile ayarlanmalı.",
                 leaf_angle="dik"),
    # Kışlık kanola (kolza). Kc 0.35 / 1.00–1.15 / 0.35: FAO-56 Tablo 12 (doğrulandı, FAO56 R
    # paketinin tablosu). Kcb (Tablo 17) ve evre süreleri buraya kaynaktan doğrulanmadan,
    # FAO'nun ilişkisiyle (Kcb_mid ≈ Kc_mid - 0.05, Kcb_end ≈ Kc_end - 0.10) girildi; sonbahar
    # ekimli uzun sezon için evreler buğdaya benzer oranlarda (gerçek ekim–hasat tarihine
    # ölçeklenir). Kök derinliği, p ve Ky genel değerler: yerel veriyle kalibre edilmeli.
    "kanola": Crop("Kışlık kanola", 0.35, 1.075, 0.35, 30, 150, 45, 30, 0.15, 1.025, 0.25,
                   zr_min=0.20, zr_max=1.20, p=0.60, height_m=1.2, ky=1.0,
                   cutoff_frac_late=0.3,
                   note="Çiçeklenme ve kapsül dolumu suya en hassas dönem. Çiçeklenmede sarı "
                        "çiçekler uydu yansımasını değiştirir: yeşillik düşmüş görünür, stres değildir.",
                   leaf_angle="yatay", caution=("ciceklenme",)),
}


#: FAO-56 tablolarının geçerli olduğu standart iklim: RHmin %45, u2 2 m/s.
STD_U2 = 2.0
STD_RH_MIN = 45.0


def climate_term(u2: float | None, rh_min: float | None, height_m: float) -> float:
    """[0.04 (u2 - 2) - 0.004 (RHmin - 45)] (h/3)^0.3 — FAO-56 Denk. 62, 70 ve 72'deki ortak terim.

    Denklemin geçerli aralıkları (1 ≤ u2 ≤ 6 m/s, 20 ≤ RHmin ≤ 80 %, 0.1 ≤ h ≤ 10 m)
    dışındaki değerler sınıra çekilir; eksik veri standart iklim sayılır (terim 0)."""
    u = STD_U2 if u2 is None else min(6.0, max(1.0, u2))
    rh = STD_RH_MIN if rh_min is None else min(80.0, max(20.0, rh_min))
    h = min(10.0, max(0.1, height_m))
    return (0.04 * (u - STD_U2) - 0.004 * (rh - STD_RH_MIN)) * (h / 3) ** 0.3


def kc_mid_climate_adjusted(crop: Crop, u2: float, rh_min: float) -> float:
    """Kc_mid'i rüzgar ve minimum neme göre düzeltir (FAO-56 Denk. 62)."""
    return crop.kc_mid + climate_term(u2, rh_min, crop.height_m)


def adjust_for_climate(crop: Crop, mid: tuple[float | None, float | None],
                       late: tuple[float | None, float | None]) -> Crop:
    """Kcb_mid ve Kcb_end'i yerel iklime göre düzeltir (FAO-56 Denk. 70).

    `mid` / `late`: orta ve son dönemin ortalama (u2, RHmin) değerleri. Kcb_end yalnızca
    0.45'ten büyükse düzeltilir (kuru hasat edilen ürünlerde düzeltme yapılmaz)."""
    kcb_mid = crop.kcb_mid + climate_term(*mid, crop.height_m)
    kcb_end = crop.kcb_end + climate_term(*late, crop.height_m) if crop.kcb_end >= 0.45 else crop.kcb_end
    return replace(crop, kcb_mid=kcb_mid, kcb_end=kcb_end)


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


def kcb_on_day(crop: Crop, dap: int) -> float:
    """Ekimden sonraki gün (dap) için tablo Kcb'si (FAO-56 Şekil 34 eğrisi); sezon dışında 0."""
    if dap < 0 or dap >= crop.season_length:
        return 0.0
    a = crop.l_ini
    b = a + crop.l_dev
    c = b + crop.l_mid
    if dap < a:
        return crop.kcb_ini
    if dap < b:
        return crop.kcb_ini + (dap - a) / crop.l_dev * (crop.kcb_mid - crop.kcb_ini)
    if dap < c:
        return crop.kcb_mid
    return crop.kcb_mid + (dap - c) / crop.l_late * (crop.kcb_end - crop.kcb_mid)


def stage_of(crop: Crop, dap: int) -> str:
    """"ini" | "dev" | "mid" | "late" | "out" (sezon dışı)."""
    if dap < 0 or dap >= crop.season_length:
        return "out"
    if dap < crop.l_ini:
        return "ini"
    if dap < crop.l_ini + crop.l_dev:
        return "dev"
    if dap < crop.l_ini + crop.l_dev + crop.l_mid:
        return "mid"
    return "late"


def root_depth_on_day(crop: Crop, dap: int) -> float:
    """Kök derinliği: ekimden orta döneme kadar doğrusal artar, sonra sabit."""
    if dap <= 0:
        return crop.zr_min
    full = crop.l_ini + crop.l_dev
    if dap >= full:
        return crop.zr_max
    return crop.zr_min + dap / full * (crop.zr_max - crop.zr_min)
