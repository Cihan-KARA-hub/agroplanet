"""Daily water balance, FAO-56 dual coefficient method (Chapter 7) + root zone balance (Chapter 8).

The plant's daily water consumption has two parts:

    ETc_adj = (Ks · Kcb + Ke) · ET0                                        (Denk. 80)

    Kcb  plant transpiration (basal crop coefficient; table or satellite NDVI)
    Ks   water stress coefficient (transpiration falls when the root zone dries)
    Ke   evaporation from the soil: high after rain or irrigation, falls as the surface dries

Two separate stores are tracked:
  - Surface layer (Ze ≈ 10 cm), depletion De: determines evaporation            (Eq. 77)
  - Root zone (Zr, grows with the roots), depletion Dr: determines transpiration and irrigation
    belirler                                                              (Denk. 85)

Simplifications (deliberate):
  - Surface runoff (RO) and capillary rise (CR) are zero; rain enters the soil as it is.
  - Transpiration from the surface layer (Tew) is neglected (also negligible in FAO-56 for
    crops that are not shallow-rooted).
  - As the root zone grows, the new soil below is assumed to be at field capacity;
    so Dr does not change with growth.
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
    irrigation: float = 0.0          # mm, net water reaching the field
    kcb_override: float | None = None  # uydudan gelen Kcb
    u2: float | None = None          # mean wind at 2 m, m/s (2 m/s if missing)
    rh_min: float | None = None      # minimum relative humidity, % (45% if missing)
    irrigation_fw: float | None = None  # fraction wetted by this irrigation; None = the field's method


@dataclass
class DayState:
    day: date
    dap: int
    in_season: bool
    kcb: float          # basal crop coefficient (transpiration)
    ke: float           # evaporation coefficient
    kc_max: float
    few: float          # fraction of surface that is both wetted and exposed
    zr: float
    taw: float
    raw: float
    p: float
    ks: float
    et0: float
    etc: float          # unstressed consumption = (Kcb + Ke) · ET0
    etc_adj: float      # actual consumption = (Ks · Kcb + Ke) · ET0
    evaporation: float  # Ke · ET0
    p_eff: float        # rain entering the soil (RO = 0)
    irrigation: float
    dp: float           # percolation below the root zone
    dr: float           # end-of-day root zone depletion
    de: float           # end-of-day surface layer depletion
    tew: float

    @property
    def kc(self) -> float:
        """Total coefficient Kcb + Ke (the equivalent of the single-coefficient Kc)."""
        return self.kcb + self.ke

    @property
    def transpiration(self) -> float:
        return self.etc_adj - self.evaporation

    @property
    def needs_water(self) -> bool:
        """Depletion exceeded the readily available water (RAW) at the end of the day: if not irrigated, the plant is stressed TOMORROW.

        Today's stress is `ks < 1`: in FAO-56, Ks is computed from the previous day's depletion.
        The two say the same thing one day apart; the irrigation decision looks at `needs_water`, while the count of stressed days
        and the yield loss look at `ks`."""
        return self.dr > self.raw


@dataclass
class Field:
    crop: Crop
    soil: Soil
    planting: date
    irrigation_fw: float = 1.0           # fraction wetted by the irrigation method (FAO-56 Table 20)
    initial_depletion_frac: float = 0.0  # how much of TAW is depleted at the start
    initial_evap_frac: float = 0.0       # how much of TEW is depleted at the start
    ze_m: float = ZE_M


def adjusted_p(p_table: float, etc: float) -> float:
    """Adjusts p for the daily ETc (note to FAO-56 Table 22)."""
    return min(0.8, max(0.1, p_table + 0.04 * (5 - etc)))


def stress_coefficient(dr: float, taw: float, raw: float) -> float:
    """Ks (FAO-56 Denk. 84)."""
    if dr <= raw:
        return 1.0
    if taw <= raw:
        return 0.0
    return max(0.0, (taw - dr) / (taw - raw))


def kc_max(kcb: float, u2: float | None, rh_min: float | None, height_m: float) -> float:
    """Upper limit of Kc after rain or irrigation (FAO-56 Eq. 72)."""
    return max(1.2 + climate_term(u2, rh_min, height_m), kcb + 0.05)


def cover_fraction(kcb: float, kcmax: float, height_m: float, kc_min: float = KC_MIN) -> float:
    """Fraction of the surface covered by the plant, fc (FAO-56 Eq. 76), 0–0.99."""
    if kcb <= kc_min or kcmax <= kc_min:
        return 0.0
    return min(0.99, ((kcb - kc_min) / (kcmax - kc_min)) ** (1 + 0.5 * height_m))


def evaporation_reduction(de_prev: float, tew: float, rew: float) -> float:
    """Kr (FAO-56 Eq. 74): 1 while the surface is wet (stage 1), falls to 0 as it dries (stage 2)."""
    if de_prev <= rew:
        return 1.0
    if tew <= rew:
        return 0.0
    return max(0.0, (tew - de_prev) / (tew - rew))


def crop_height(crop: Crop, kcb: float) -> float:
    """Plant height approximation: grows with the ratio of Kcb to full cover (at least 5 cm)."""
    span = crop.kcb_mid - KC_MIN
    frac = (kcb - KC_MIN) / span if span > 0 else 0.0
    return max(0.05, min(1.0, frac) * crop.height_m)


@dataclass
class WaterBalance:
    field: Field
    dr: float | None = None
    de: float | None = None
    fw: float = RAIN_FW                 # fraction wetted by the last wetting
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

        # --- coefficients
        if not in_season:
            kcb = 0.0                                 # before sowing / after harvest: no transpiration
        elif d.kcb_override is not None:
            kcb = d.kcb_override
        else:
            kcb = kcb_on_day(crop, dap)
        h = crop_height(crop, kcb)
        kcmax = kc_max(kcb, d.u2, d.rh_min, h)
        fc = cover_fraction(kcb, kcmax, h)

        # Which surface today's wetting wetted (Table 20): rain wets everywhere, irrigation depends on the method.
        wet_today = d.precip > 0 or d.irrigation > 0
        if d.precip > 0:
            self.fw = RAIN_FW
        elif d.irrigation > 0:
            self.fw = d.irrigation_fw if d.irrigation_fw is not None else f.irrigation_fw
        fw = self.fw
        few = max(0.01, min(1 - fc, fw))              # Denk. 75

        # --- surface layer and evaporation (Eq. 71, 74, 77)
        # Wetting is taken to occur at the start of the day: De is first reduced by rain/irrigation, and Kr is computed accordingly.
        irr_on_wetted = d.irrigation / fw if fw > 0 else 0.0
        de_start = max(0.0, self.de - d.precip - irr_on_wetted) if wet_today else self.de
        kr = evaporation_reduction(de_start, tew, rew)
        ke = min(kr * (kcmax - kcb), few * kcmax)
        ke = max(0.0, ke)
        evaporation = ke * d.et0
        dpe = max(0.0, d.precip + irr_on_wetted - self.de)
        de = self.de - d.precip - irr_on_wetted + evaporation / few + dpe
        self.de = min(max(de, 0.0), tew)

        # --- root zone (Eq. 84–88)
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
    """Adjusts Kcb_mid/Kcb_end for the mean wind and minimum humidity of the mid and late stages
    (FAO-56 Eq. 70). If there is no climate data for those stages, the table values stay."""
    from .crops import adjust_for_climate

    def means(stage: str) -> tuple[float | None, float | None]:
        sel = [d for d in days if stage_of(crop, days_after_planting(d.day, planting)) == stage]
        u = [d.u2 for d in sel if d.u2 is not None]
        rh = [d.rh_min for d in sel if d.rh_min is not None]
        return (sum(u) / len(u) if u else None, sum(rh) / len(rh) if rh else None)

    return adjust_for_climate(crop, means("mid"), means("late"))
