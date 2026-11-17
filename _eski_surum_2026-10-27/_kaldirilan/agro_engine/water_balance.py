"""Kök bölgesi günlük su dengesi (FAO-56 Bölüm 8, tek katsayılı Kc).

Durum değişkeni Dr: kök bölgesindeki tükenme, mm (0 = tarla kapasitesi).
    Dr[i] = Dr[i-1] - P_eff - I + ETc_adj + DP
Basitleştirmeler (bilinçli, Faz 2'de gözden geçirilecek):
  - Yüzey akışı (RO) ve kılcal yükselme (CR) sıfır kabul edilir.
  - ET0'ın %20'sinden küçük günlük yağış etkisiz sayılır (FAO-56, Bölüm 8:
    bu kadar yağış genellikle tamamen buharlaşır).
  - Kök bölgesi büyürken alttaki yeni toprak tabakasının tarla
    kapasitesinde olduğu varsayılır; bu yüzden Dr büyümeyle değişmez.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .crops import Crop, days_after_planting, kc_on_day, root_depth_on_day
from .soils import Soil


@dataclass
class DayInput:
    day: date
    et0: float            # mm
    precip: float = 0.0   # mm
    irrigation: float = 0.0  # mm, tarlaya ulaşan net su
    kc_override: float | None = None  # uydudan gelen Kc (Faz 2)


@dataclass
class DayState:
    day: date
    dap: int
    kc: float
    zr: float
    taw: float
    raw: float
    p: float
    ks: float
    et0: float
    etc: float       # potansiyel ETc = Kc * ET0
    etc_adj: float   # stresle düzeltilmiş
    p_eff: float
    irrigation: float
    dp: float        # derine sızma
    dr: float        # gün sonu tükenme

    @property
    def stressed(self) -> bool:
        return self.dr > self.raw


@dataclass
class Field:
    crop: Crop
    soil: Soil
    planting: date
    kc_mid: float | None = None  # iklim düzeltmeli Kc_mid (opsiyonel)
    initial_depletion_frac: float = 0.0  # ekimde TAW'ın ne kadarı tükenmiş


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


@dataclass
class WaterBalance:
    field: Field
    dr: float | None = None
    history: list[DayState] = field(default_factory=list)

    def step(self, d: DayInput) -> DayState:
        f = self.field
        dap = days_after_planting(d.day, f.planting)
        zr = root_depth_on_day(f.crop, dap)
        taw = f.soil.taw(zr)
        if self.dr is None:
            self.dr = f.initial_depletion_frac * taw

        kc = d.kc_override if d.kc_override is not None else kc_on_day(f.crop, dap, f.kc_mid)
        etc = kc * d.et0
        p = adjusted_p(f.crop.p, etc)
        raw = p * taw

        dr_prev = min(self.dr, taw)
        ks = stress_coefficient(dr_prev, taw, raw)
        etc_adj = ks * etc

        p_eff = d.precip if d.precip >= 0.2 * d.et0 else 0.0
        water_in = p_eff + d.irrigation
        dp = max(0.0, water_in - etc_adj - dr_prev)
        dr = dr_prev - water_in + etc_adj + dp
        dr = min(max(dr, 0.0), taw)
        self.dr = dr

        state = DayState(d.day, dap, kc, zr, taw, raw, p, ks, d.et0, etc,
                         etc_adj, p_eff, d.irrigation, dp, dr)
        self.history.append(state)
        return state

    def run(self, days: list[DayInput]) -> list[DayState]:
        return [self.step(d) for d in days]
