"""Günlük su dengesi, FAO-56 çift katsayılı yöntem (Bölüm 7) + kök bölgesi dengesi (Bölüm 8).

Bitkinin günlük su tüketimi iki parçadır:

    ETc_adj = (Ks · Kcb + Ke) · ET0                                        (Denk. 80)

    Kcb  bitkinin terlemesi (temel bitki katsayısı; tablo ya da uydu NDVI'ı)
    Ks   su stresi katsayısı (kök bölgesi kuruyunca terleme azalır)
    Ke   topraktan buharlaşma: yağmur ya da sulamadan sonra yüksek, yüzey kurudukça düşer

İki ayrı depo izlenir:
  - Yüzey katmanı (Ze ≈ 10 cm), açık De: buharlaşmayı belirler            (Denk. 77)
  - Kök bölgesi (Zr, kökle birlikte büyür), açık Dr: terlemeyi ve sulamayı
    belirler                                                              (Denk. 85)

Basitleştirmeler (bilinçli):
  - Yüzey akışı (RO) ve kılcal yükselme (CR) sıfır; yağış olduğu gibi toprağa girer.
  - Yüzey katmanındaki terleme (Tew) ihmal edilir (FAO-56'da da sığ köklü olmayan
    ürünlerde ihmal edilebilir).
  - Kök bölgesi büyürken alttaki yeni toprağın tarla kapasitesinde olduğu varsayılır;
    bu yüzden Dr büyümeyle değişmez.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from ..config import KC_MIN, RAIN_FW
from .crops import Crop, climate_term, days_after_planting, kcb_on_day, root_depth_on_day, stage_of
from .soils import ZE_M, Soil


@dataclass
class DayInput:
    day: date
    et0: float                       # mm
    precip: float = 0.0              # mm
    irrigation: float = 0.0          # mm, tarlaya ulaşan net su
    kcb_override: float | None = None  # uydudan gelen Kcb
    u2: float | None = None          # 2 m'de ortalama rüzgâr, m/s (yoksa 2 m/s)
    rh_min: float | None = None      # en düşük bağıl nem, % (yoksa %45)
    irrigation_fw: float | None = None  # bu sulamanın ıslattığı oran; None = tarlanın yöntemi


@dataclass
class DayState:
    day: date
    dap: int
    in_season: bool
    kcb: float          # temel bitki katsayısı (terleme)
    ke: float           # buharlaşma katsayısı
    kc_max: float
    few: float          # hem ıslanan hem açıkta kalan yüzey oranı
    zr: float
    taw: float
    raw: float
    p: float
    ks: float
    et0: float
    etc: float          # stressiz tüketim = (Kcb + Ke) · ET0
    etc_adj: float      # gerçek tüketim = (Ks · Kcb + Ke) · ET0
    evaporation: float  # Ke · ET0
    p_eff: float        # toprağa giren yağış (RO = 0)
    irrigation: float
    dp: float           # kök bölgesinin altına sızma
    dr: float           # gün sonu kök bölgesi açığı
    de: float           # gün sonu yüzey katmanı açığı
    tew: float

    @property
    def kc(self) -> float:
        """Toplam katsayı Kcb + Ke (tek katsayılı Kc'nin karşılığı)."""
        return self.kcb + self.ke

    @property
    def transpiration(self) -> float:
        return self.etc_adj - self.evaporation

    @property
    def needs_water(self) -> bool:
        """Gün sonunda açık kolay alınabilir suyu (RAW) aştı: sulanmazsa bitki YARIN zorlanır.

        Bugünkü stres ise `ks < 1`'dir: FAO-56'da Ks bir önceki günün açığından hesaplanır.
        İkisi bir gün kayıklıkla aynı şeyi söyler; sulama kararı `needs_water`'a, stresli gün
        sayımı ve verim kaybı `ks`'ye bakar."""
        return self.dr > self.raw


@dataclass
class Field:
    crop: Crop
    soil: Soil
    planting: date
    irrigation_fw: float = 1.0           # sulama yönteminin ıslattığı oran (FAO-56 Tablo 20)
    initial_depletion_frac: float = 0.0  # başlangıçta TAW'ın ne kadarı tükenmiş
    initial_evap_frac: float = 0.0       # başlangıçta TEW'in ne kadarı tükenmiş
    ze_m: float = ZE_M


def adjusted_p(p_table: float, etc: float) -> float:
    """p'yi günlük ETc'ye göre ayarlar (FAO-56 Tablo 22 notu)."""
    return min(0.8, max(0.1, p_table + 0.04 * (5 - etc)))


def stress_coefficient(dr: float, taw: float, raw: float) -> float:
    """Ks (FAO-56 Denk. 84)."""
    if dr <= raw:
        return 1.0
    if taw <= raw:
        return 0.0
    return max(0.0, (taw - dr) / (taw - raw))


def kc_max(kcb: float, u2: float | None, rh_min: float | None, height_m: float) -> float:
    """Yağmur ya da sulamadan sonra Kc'nin üst sınırı (FAO-56 Denk. 72)."""
    return max(1.2 + climate_term(u2, rh_min, height_m), kcb + 0.05)


def cover_fraction(kcb: float, kcmax: float, height_m: float, kc_min: float = KC_MIN) -> float:
    """Bitkinin örttüğü yüzey oranı fc (FAO-56 Denk. 76), 0–0.99."""
    if kcb <= kc_min or kcmax <= kc_min:
        return 0.0
    return min(0.99, ((kcb - kc_min) / (kcmax - kc_min)) ** (1 + 0.5 * height_m))


def evaporation_reduction(de_prev: float, tew: float, rew: float) -> float:
    """Kr (FAO-56 Denk. 74): yüzey ıslakken 1 (1. evre), kurudukça 0'a iner (2. evre)."""
    if de_prev <= rew:
        return 1.0
    if tew <= rew:
        return 0.0
    return max(0.0, (tew - de_prev) / (tew - rew))


def crop_height(crop: Crop, kcb: float) -> float:
    """Bitki boyu yaklaşımı: Kcb'nin tam örtüye oranıyla büyür (en az 5 cm)."""
    span = crop.kcb_mid - KC_MIN
    frac = (kcb - KC_MIN) / span if span > 0 else 0.0
    return max(0.05, min(1.0, frac) * crop.height_m)


@dataclass
class WaterBalance:
    field: Field
    dr: float | None = None
    de: float | None = None
    fw: float = RAIN_FW                 # son ıslatmanın ıslattığı oran
    history: list[DayState] = field(default_factory=list)

    def step(self, d: DayInput) -> DayState:
        f = self.field
        crop, soil = f.crop, f.soil
        dap = days_after_planting(d.day, f.planting)
        in_season = stage_of(crop, dap) != "out"
        zr = root_depth_on_day(crop, dap)
        taw = soil.taw(zr)
        tew = soil.tew(f.ze_m)
        rew = min(soil.rew, tew)
        if self.dr is None:
            self.dr = f.initial_depletion_frac * taw
        if self.de is None:
            self.de = f.initial_evap_frac * tew

        # --- katsayılar
        if not in_season:
            kcb = 0.0                                 # ekim öncesi / hasat sonrası: terleme yok
        elif d.kcb_override is not None:
            kcb = d.kcb_override
        else:
            kcb = kcb_on_day(crop, dap)
        h = crop_height(crop, kcb)
        kcmax = kc_max(kcb, d.u2, d.rh_min, h)
        fc = cover_fraction(kcb, kcmax, h)

        # Bugünün ıslatması hangi yüzeyi ıslattı (Tablo 20): yağmur her yeri, sulama yöntemine göre.
        wet_today = d.precip > 0 or d.irrigation > 0
        if d.precip > 0:
            self.fw = RAIN_FW
        elif d.irrigation > 0:
            self.fw = d.irrigation_fw if d.irrigation_fw is not None else f.irrigation_fw
        fw = self.fw
        few = max(0.01, min(1 - fc, fw))              # Denk. 75

        # --- yüzey katmanı ve buharlaşma (Denk. 71, 74, 77)
        # Islatma günün başında olmuş sayılır: De önce yağış/sulamayla azalır, Kr ona göre hesaplanır.
        irr_on_wetted = d.irrigation / fw if fw > 0 else 0.0
        de_start = max(0.0, self.de - d.precip - irr_on_wetted) if wet_today else self.de
        kr = evaporation_reduction(de_start, tew, rew)
        ke = min(kr * (kcmax - kcb), few * kcmax)
        ke = max(0.0, ke)
        evaporation = ke * d.et0
        dpe = max(0.0, d.precip + irr_on_wetted - self.de)
        de = self.de - d.precip - irr_on_wetted + evaporation / few + dpe
        self.de = min(max(de, 0.0), tew)

        # --- kök bölgesi (Denk. 84–88)
        etc = (kcb + ke) * d.et0
        p = adjusted_p(crop.p, etc)
        raw = p * taw
        dr_prev = min(self.dr, taw)
        ks = stress_coefficient(dr_prev, taw, raw)
        etc_adj = (ks * kcb + ke) * d.et0

        water_in = d.precip + d.irrigation
        dp = max(0.0, water_in - etc_adj - dr_prev)
        dr = dr_prev - water_in + etc_adj + dp
        self.dr = min(max(dr, 0.0), taw)

        state = DayState(d.day, dap, in_season, kcb, ke, kcmax, few, zr, taw, raw, p, ks, d.et0, etc,
                         etc_adj, evaporation, d.precip, d.irrigation, dp, self.dr, self.de, tew)
        self.history.append(state)
        return state

    def run(self, days: list[DayInput]) -> list[DayState]:
        return [self.step(d) for d in days]


def climate_adjusted(crop: Crop, planting: date, days: list[DayInput]) -> Crop:
    """Kcb_mid/Kcb_end'i, orta ve son dönemin ortalama rüzgâr ve en düşük nemine göre düzeltir
    (FAO-56 Denk. 70). O dönemlerde iklim verisi yoksa tablo değerleri kalır."""
    from .crops import adjust_for_climate

    def means(stage: str) -> tuple[float | None, float | None]:
        sel = [d for d in days if stage_of(crop, days_after_planting(d.day, planting)) == stage]
        u = [d.u2 for d in sel if d.u2 is not None]
        rh = [d.rh_min for d in sel if d.rh_min is not None]
        return (sum(u) / len(u) if u else None, sum(rh) / len(rh) if rh else None)

    return adjust_for_climate(crop, means("mid"), means("late"))
