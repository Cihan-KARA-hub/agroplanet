"""Assessment of satellite observations for crop and water (per crop, within the season).

Two questions for every clear satellite day:

1. Leaves (canopy): are leaves declining, or are the leaves staying but yellowing?
   The ESA biophysical model gives leaf area (LAI) and chlorophyll per leaf (Cab = CCC/LAI)
   separately. Relative to the field's own earlier observations:
     - Cab falls, LAI does not fall  → "sararma" (yellowing)   (nitrogen deficiency, disease, early ripening)
     - LAI falls                    → "yaprak_kaybi" (leaf loss) (hail, lodging, pests, ripening, harvest)

2. Water: two independent satellite signals and the FAO-56 water balance.
   The satellite signals are relative to the field's days in this season BEFORE that day that were unstressed (Ks = 1 in FAO-56) and
   that the satellite also found normal (causal reference; at least 4 days are needed):
     a) leaf water (Cw = CWC/LAI) clearly below the reference,
     b) NDMI lower than expected for its greenness (NDVI): an NDMI = a + b·NDVI line is fitted
        from the unstressed days and the residual is measured in standard deviations.
   The satellite says "dry" only when both agree. FAO-56 says "stress": Ks < 1 (that day or the previous 3 days).
     satellite dry + FAO-56 stress  → "su_stresi" (water stress)   (two independent pieces of evidence)
     satellite dry + FAO-56 normal → "kontrol" (check)             (it may not be water, or the water balance
                                                 has the rainfall/soil wrong: look at the field)
     satellite normal + FAO-56 stress → "model_kuru" (model dry)   (the water balance probably computes too dry)
     ikisi de normal           → "normal"
   Confidence: persistence (two consecutive clear observations), the model's domain of validity and the accuracy of the angles.

Days that are not assessed (recorded with the reason): out of season, few leaves (LAI < 1:
ratios are unstable), after yellowing (water loss during ripening is natural), crop-specific attention periods
(canola flowering, maize tassel, sunflower head: reflectance changes for non-plant reasons).

The thresholds are generic starting values (config.py); they must be calibrated with field measurements.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from statistics import median

from ..config import (ASSESS_CAB_DROP, ASSESS_CW_DROP, ASSESS_KS_LOOKBACK_DAYS, ASSESS_LAI_DROP,
                      ASSESS_MIN_REFERENCE, ASSESS_NDMI_Z, ASSESS_NDMI_SIGMA_MIN, ASSESS_PRIOR_OBS,
                      BIOPHYS_LAI_MIN, NDYI_FLOWER_RISE)
from ..core.crops import Crop, days_after_planting, stage_of

#: Maize tassel and sunflower head: from the start of the mid stage (days).
CAUTION_WINDOWS = {"puskul": (-7, 14), "tabla": (-7, 21)}


@dataclass
class Assessment:
    day: date
    lai: float | None
    cab: float | None
    cw: float | None
    canopy: str | None = None          # "normal" | "sararma" | "yaprak_kaybi"
    water: str | None = None           # "normal" | "su_stresi" | "kontrol" | "model_kuru"
    confidence: str | None = None      # "yuksek" | "orta" | "dusuk"
    skipped: str | None = None         # reason if not assessed
    details: dict = field(default_factory=dict)


def _flowering_days(obs, baseline_from) -> set[date]:
    """Canola flowering: yellowness index (NDYI) clearly above the season baseline."""
    vals = [o.ndyi for o in obs if o.ndyi is not None]
    if len(vals) < 3:
        return set()
    base = median(vals)
    return {o.day for o in obs if o.ndyi is not None and o.ndyi - base >= NDYI_FLOWER_RISE}


def caution_reason(crop: Crop, planting: date, day: date, flowering: set[date]) -> str | None:
    if "ciceklenme" in crop.caution and day in flowering:
        return "ciceklenme"
    mid_start = planting + timedelta(days=crop.l_ini + crop.l_dev)
    for kind, (a, b) in CAUTION_WINDOWS.items():
        if kind in crop.caution and mid_start + timedelta(days=a) <= day <= mid_start + timedelta(days=b):
            return kind
    return None


def _linear_fit(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx > 0 else 0.0
    a = my - b * mx
    res = [y - (a + b * x) for x, y in zip(xs, ys)]
    sd = (sum(r * r for r in res) / max(1, n - 2)) ** 0.5
    return a, b, sd


def assess_season(obs, ks_by_day: dict[date, float], crop: Crop, planting: date, end: date,
                  senescence: date | None = None) -> list[Assessment]:
    """`obs`: list of optical.series.Observation (may be unordered), `ks_by_day`: FAO-56 Ks."""
    season = sorted((o for o in obs if o.usable and planting <= o.day <= end), key=lambda o: o.day)
    flowering = _flowering_days(season, planting)

    def soil_stress(day: date) -> bool | None:
        ks = [ks_by_day[day - timedelta(days=i)] for i in range(ASSESS_KS_LOOKBACK_DAYS + 1)
              if day - timedelta(days=i) in ks_by_day]
        return None if not ks else min(ks) < 1.0

    out: list[Assessment] = []
    evaluable = []
    for o in season:
        a = Assessment(o.day, o.lai, o.cab, o.cw)
        out.append(a)
        if stage_of(crop, days_after_planting(o.day, planting)) == "out":
            a.skipped = "sezon_disi"
        elif senescence and o.day > senescence:
            a.skipped = "sararma_sonrasi"
        elif (reason := caution_reason(crop, planting, o.day, flowering)):
            a.skipped = reason
        elif o.lai is None:
            a.skipped = "biyofizik_yok"
        elif o.lai < BIOPHYS_LAI_MIN or o.cab is None:
            a.skipped = "az_yaprak"
        else:
            evaluable.append((a, o))

    # --- water: the reference is built CAUSALLY: each day is compared only with days BEFORE it that were unstressed in FAO-56 and
    # that the satellite also found normal. This way dry days do not pull the reference towards themselves
    # and the calculation matches how the system actually runs every day (without knowing the future).
    ref: list = []

    prev_dry = False
    history: list = []          # previous assessable observations for the leaf assessment
    for a, o in evaluable:
        # --- leaves: relative to the median of previous observations
        prior = history[-ASSESS_PRIOR_OBS:]
        if len(prior) >= 2:
            lai_prev = median(p.lai for p in prior)
            cab_prev = median(p.cab for p in prior)
            lai_change = o.lai / lai_prev - 1 if lai_prev else 0.0
            cab_change = o.cab / cab_prev - 1 if cab_prev else 0.0
            a.details.update(lai_change=round(lai_change, 3), cab_change=round(cab_change, 3))
            if lai_change <= -ASSESS_LAI_DROP:
                a.canopy = "yaprak_kaybi"
            elif cab_change <= -ASSESS_CAB_DROP:
                a.canopy = "sararma"
            else:
                a.canopy = "normal"
        history.append(o)

        # --- su
        stress = soil_stress(o.day)
        a.details["ks_stres"] = stress
        if o.cw is None or o.ndmi is None or o.ndvi is None:
            a.details["su"] = "veri_yok"
            prev_dry = False
            continue
        if len(ref) < ASSESS_MIN_REFERENCE:
            a.details["su"] = "referans_yetersiz"
            if stress is False:
                ref.append(o)
            prev_dry = False
            continue
        cw_ref = median(r.cw for r in ref)
        fa, fb, sd = _linear_fit([r.ndvi for r in ref], [r.ndmi for r in ref])
        sigma = max(sd, ASSESS_NDMI_SIGMA_MIN)
        cw_anom = o.cw / cw_ref - 1
        z = (o.ndmi - (fa + fb * o.ndvi)) / sigma
        dry = cw_anom <= -ASSESS_CW_DROP and z <= -ASSESS_NDMI_Z
        if stress is False and not dry:
            ref.append(o)
        a.details.update(cw_anom=round(cw_anom, 3), ndmi_z=round(z, 2), uydu_kuru=dry)
        if dry and stress:
            a.water = "su_stresi"
        elif dry:
            a.water = "kontrol"
        elif stress:
            a.water = "model_kuru"
        else:
            a.water = "normal"
        persistent = dry and prev_dry
        prev_dry = dry
        weak = o.bio_low_confidence or o.angles_approx
        if a.water == "normal":
            a.confidence = "orta" if weak else "yuksek"
        elif persistent and not weak:
            a.confidence = "yuksek"
        elif persistent or not weak:
            a.confidence = "orta"
        else:
            a.confidence = "dusuk"
    return out
