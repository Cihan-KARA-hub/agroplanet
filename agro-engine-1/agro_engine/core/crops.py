"""Crop parameters and the FAO-56 single coefficient Kc curve.

The values are taken from the Mediterranean / generic values in FAO-56 Table 11 (stage lengths), Table 12 (single
coefficient Kc), Table 17 (dual coefficient Kcb) and Table 22 (rooting depth, p). The water balance works with
the dual coefficient method (Kcb + Ke); the single coefficient Kc remains only for
comparison and old outputs.
They must always be calibrated to the local sowing date, variety and climate;
the stage lengths can be changed from the command line (--stages) and in Phase 2 will be
corrected per field with satellite NDVI.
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
    l_ini: int   # days
    l_dev: int
    l_mid: int
    l_late: int
    # Basal crop coefficients of the dual coefficient method (FAO-56 Table 17): plant transpiration
    # only; evaporation from the soil is computed separately with Ke.
    kcb_ini: float
    kcb_mid: float
    kcb_end: float
    zr_min: float  # m, effective rooting depth at sowing
    zr_max: float  # m
    p: float       # readily available water fraction (for ETc = 5 mm/day)
    height_m: float
    ky: float      # yield response coefficient (FAO-33), season total; approximate
    # How much of the last stage (ripening) must pass before irrigation is stopped.
    # 0 = stop at the start of ripening, 1 = irrigate until harvest.
    cutoff_frac_late: float = 0.4
    note: str = ""
    # Crop-specific properties for the satellite interpretation.
    # Leaf posture: "dik" (erect, cereals) | "orta" (medium) | "yatay" (horizontal, sunflower, canola). ESA's generic
    # biophysical network assumes an average posture; it estimates leaf area with a larger error margin for
    # horizontal-leaved crops and chlorophyll for erect-leaved ones.
    leaf_angle: str = "orta"
    # Periods in which reflectance changes for a non-plant reason and no warning is given:
    # "ciceklenme" (flowering; canola's yellow flowers, detected with NDYI), "puskul" (tassel; maize),
    # "tabla" (head; sunflower). The codes are in analysis/assessment.py.
    caution: tuple[str, ...] = ()

    @property
    def season_length(self) -> int:
        return self.l_ini + self.l_dev + self.l_mid + self.l_late

    @property
    def irrigation_cutoff_dap(self) -> int:
        """After this day irrigation is not recommended (approaching physiological maturity)."""
        return self.l_ini + self.l_dev + self.l_mid + round(self.cutoff_frac_late * self.l_late)

    def with_stages(self, l_ini: int, l_dev: int, l_mid: int, l_late: int) -> "Crop":
        return replace(self, l_ini=l_ini, l_dev=l_dev, l_mid=l_mid, l_late=l_late)

    def fitted_to(self, season_days: int) -> "Crop":
        """Scales the stage lengths in proportion to the real season length (sowing to harvest).

        The table assumes an "average" season (winter wheat 240 days). If we do not use the harvest date
        when it is known, Kc drops to zero before harvest or the plant
        is assumed to be drawing water after harvest. Proportional scaling is rough but consistent;
        if exact lengths for the variety and region are known, `with_stages` should be used.
        """
        if season_days <= 0 or season_days == self.season_length:
            return self
        lengths = [self.l_ini, self.l_dev, self.l_mid, self.l_late]
        scaled = [max(1, round(x * season_days / self.season_length)) for x in lengths]
        scaled[2] += season_days - sum(scaled)  # rounding difference goes to the mid stage
        return self.with_stages(*scaled)


CROPS: dict[str, Crop] = {
    # Sunflower, Mediterranean: 25/35/45/25 days; Kc 0.35 / 1.0-1.15 / 0.35
    "aycicegi": Crop("Ayçiçeği", 0.35, 1.05, 0.35, 25, 35, 45, 25, 0.15, 1.00, 0.25,
                     zr_min=0.20, zr_max=1.20, p=0.45, height_m=2.0, ky=0.95,
                     cutoff_frac_late=0.3,
                     note="Çiçeklenme ve tane dolumu suya en hassas dönem.",
                     leaf_angle="yatay", caution=("tabla",)),
    # Grain maize: 30/40/50/30 days; Kc 0.30 / 1.20 / 0.35, Kcb 0.15 / 1.15 / 0.15 (dries in the field and is harvested)
    "misir": Crop("Dane mısır", 0.30, 1.20, 0.35, 30, 40, 50, 30, 0.15, 1.15, 0.15,
                  zr_min=0.20, zr_max=1.20, p=0.55, height_m=2.0, ky=1.25,
                  cutoff_frac_late=0.4,
                  note="Tepe püskülü-koçan püskülü dönemindeki susuzluk verimi en çok düşürür.",
                  leaf_angle="orta", caution=("puskul",)),
    # Dry onion (from seed), Mediterranean spring: 15/25/70/40 days; Kc 0.70 / 1.05 / 0.75
    "sogan": Crop("Kuru soğan", 0.70, 1.05, 0.75, 15, 25, 70, 40, 0.15, 0.95, 0.65,
                  zr_min=0.15, zr_max=0.45, p=0.30, height_m=0.4, ky=1.1,
                  cutoff_frac_late=0.5,
                  note="Sığ köklü ve strese duyarlı: sık ve az sulama ister; "
                       "hasattan 2-3 hafta önce sulama kesilir.",
                  leaf_angle="dik"),
    # Winter wheat, Central Mediterranean (November sowing): 30/140/40/30 days; Kc 0.70 / 1.15 / 0.25
    "bugday": Crop("Kışlık buğday", 0.70, 1.15, 0.25, 30, 140, 40, 30, 0.15, 1.10, 0.15,
                   zr_min=0.20, zr_max=1.50, p=0.55, height_m=1.0, ky=1.05,
                   cutoff_frac_late=0.2,
                   note="Kış dönemi dahil; sapa kalkma, başaklanma ve çiçeklenme kritik. "
                        "Sert kışlarda Kc_ini donmuş toprakta ~0.4'e düşer.",
                   leaf_angle="dik"),
    # Winter barley: FAO-56 has no separate row for winter barley; approximated relative to winter wheat,
    # a little shorter, with the Kc values of spring barley (1.15 / 0.25).
    "arpa": Crop("Kışlık arpa", 0.70, 1.15, 0.25, 30, 130, 35, 25, 0.15, 1.10, 0.15,
                 zr_min=0.20, zr_max=1.40, p=0.55, height_m=1.0, ky=1.0,
                 cutoff_frac_late=0.2,
                 note="Buğdaydan genelde 1-2 hafta erken olgunlaşır. Dönem uzunlukları "
                      "yerel çeşide göre --stages ile ayarlanmalı.",
                 leaf_angle="dik"),
    # Winter canola (rapeseed). Kc 0.35 / 1.00–1.15 / 0.35: FAO-56 Table 12 (verified, from the FAO56 R
    # package's table). Kcb (Table 17) and the stage durations were entered here without verification from the source,
    # using FAO's relationship (Kcb_mid ≈ Kc_mid - 0.05, Kcb_end ≈ Kc_end - 0.10); for the long autumn-sown
    # season the stages are in proportions similar to wheat (scaled to the real sowing–harvest
    # dates). Rooting depth, p and Ky are generic values: they must be calibrated with local data.
    "kanola": Crop("Kışlık kanola", 0.35, 1.075, 0.35, 30, 150, 45, 30, 0.15, 1.025, 0.25,
                   zr_min=0.20, zr_max=1.20, p=0.60, height_m=1.2, ky=1.0,
                   cutoff_frac_late=0.3,
                   note="Çiçeklenme ve kapsül dolumu suya en hassas dönem. Çiçeklenmede sarı "
                        "çiçekler uydu yansımasını değiştirir: yeşillik düşmüş görünür, stres değildir.",
                   leaf_angle="yatay", caution=("ciceklenme",)),
}


#: The standard climate for which the FAO-56 tables are valid: RHmin 45%, u2 2 m/s.
STD_U2 = 2.0
STD_RH_MIN = 45.0


def climate_term(u2: float | None, rh_min: float | None, height_m: float) -> float:
    """[0.04 (u2 - 2) - 0.004 (RHmin - 45)] (h/3)^0.3 — FAO-56 Denk. 62, 70 ve 72'deki ortak terim.

    Values outside the valid ranges of the equation (1 ≤ u2 ≤ 6 m/s, 20 ≤ RHmin ≤ 80 %, 0.1 ≤ h ≤ 10 m)
    are clamped to the limit; missing data counts as the standard climate (term 0)."""
    u = STD_U2 if u2 is None else min(6.0, max(1.0, u2))
    rh = STD_RH_MIN if rh_min is None else min(80.0, max(20.0, rh_min))
    h = min(10.0, max(0.1, height_m))
    return (0.04 * (u - STD_U2) - 0.004 * (rh - STD_RH_MIN)) * (h / 3) ** 0.3


def kc_mid_climate_adjusted(crop: Crop, u2: float, rh_min: float) -> float:
    """Adjusts Kc_mid for wind and minimum humidity (FAO-56 Eq. 62)."""
    return crop.kc_mid + climate_term(u2, rh_min, crop.height_m)


def adjust_for_climate(crop: Crop, mid: tuple[float | None, float | None],
                       late: tuple[float | None, float | None]) -> Crop:
    """Adjusts Kcb_mid and Kcb_end for the local climate (FAO-56 Eq. 70).

    `mid` / `late`: the mean (u2, RHmin) values of the mid and late stages. Kcb_end is adjusted only if it is
    greater than 0.45 (no adjustment is made for crops that are harvested dry)."""
    kcb_mid = crop.kcb_mid + climate_term(*mid, crop.height_m)
    kcb_end = crop.kcb_end + climate_term(*late, crop.height_m) if crop.kcb_end >= 0.45 else crop.kcb_end
    return replace(crop, kcb_mid=kcb_mid, kcb_end=kcb_end)


def days_after_planting(day: date, planting: date) -> int:
    return (day - planting).days


def kc_on_day(crop: Crop, dap: int, kc_mid: float | None = None) -> float:
    """Kc for the day after sowing (das); returns 0 outside the season."""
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
    """The table Kcb for the day after sowing (das) (FAO-56 Figure 34 curve); 0 outside the season."""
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
    """"ini" | "dev" | "mid" | "late" | "out" (outside the season)."""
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
    """Rooting depth: increases linearly from sowing to the mid stage, then constant."""
    if dap <= 0:
        return crop.zr_min
    full = crop.l_ini + crop.l_dev
    if dap >= full:
        return crop.zr_max
    return crop.zr_min + dap / full * (crop.zr_max - crop.zr_min)
