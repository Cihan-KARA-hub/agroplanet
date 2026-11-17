"""Uydu gözlemlerinin bitki ve su açısından değerlendirmesi (ürüne göre, sezon içinde).

Her net uydu günü için iki soru:

1. Yapraklar (kanopi): yaprak mı azalıyor, yoksa yaprak duruyor ama sararıyor mu?
   ESA biyofiziksel modeli yaprak alanını (LAI) ve yaprak başına klorofili (Cab = CCC/LAI)
   ayrı verir. Tarlanın kendi önceki gözlemlerine göre:
     - Cab düşüyor, LAI düşmüyor  → "sararma"   (azot eksikliği, hastalık, erken olgunlaşma)
     - LAI düşüyor                → "yaprak_kaybi" (dolu, yatma, zararlı, olgunlaşma, hasat)

2. Su: iki bağımsız uydu işareti ve FAO-56 su dengesi.
   Uydu işaretleri, tarlanın bu sezonda O GÜNDEN ÖNCEKİ stressiz (FAO-56'da Ks = 1) ve uydunun
   da normal bulduğu günlerine göre (nedensel referans; en az 4 gün gerekir):
     a) yaprak suyu (Cw = CWC/LAI) referansın belirgin altında,
     b) NDMI, yeşilliğine (NDVI) göre beklenenden düşük: stressiz günlerden NDMI = a + b·NDVI
        doğrusu kurulur, kalıntı standart sapma cinsinden ölçülür.
   Uydu "kuru" der: ikisi birlikte. FAO-56 "stres" der: Ks < 1 (o gün ya da önceki 3 gün).
     uydu kuru + FAO-56 stres  → "su_stresi"   (iki bağımsız kanıt)
     uydu kuru + FAO-56 normal → "kontrol"     (su değil başka sebep olabilir ya da su dengesi
                                                 yağışı/toprağı yanlış biliyor: tarlaya bak)
     uydu normal + FAO-56 stres → "model_kuru" (su dengesi muhtemelen fazla kuru hesaplıyor)
     ikisi de normal           → "normal"
   Güven: kalıcılık (iki ardışık net gözlem), modelin tanım alanı ve açıların kesinliği.

Değerlendirilmeyen günler (sebebiyle birlikte kaydedilir): sezon dışı, az yaprak (LAI < 1:
oranlar kararsız), sararma sonrası (olgunlaşmada su kaybı doğal), ürüne özel dikkat dönemleri
(kanola çiçeklenmesi, mısır püskülü, ayçiçeği tablası: yansıma bitki dışı sebeple değişir).

Eşikler genel başlangıç değerleridir (config.py); saha ölçümüyle kalibre edilmelidir.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from statistics import median

from ..config import (ASSESS_CAB_DROP, ASSESS_CW_DROP, ASSESS_KS_LOOKBACK_DAYS, ASSESS_LAI_DROP,
                      ASSESS_MIN_REFERENCE, ASSESS_NDMI_Z, ASSESS_NDMI_SIGMA_MIN, ASSESS_PRIOR_OBS,
                      BIOPHYS_LAI_MIN, NDYI_FLOWER_RISE)
from ..core.crops import Crop, days_after_planting, stage_of

#: Mısır püskülü ve ayçiçeği tablası: orta dönemin başından itibaren (gün).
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
    skipped: str | None = None         # değerlendirilmediyse sebebi
    details: dict = field(default_factory=dict)


def _flowering_days(obs, baseline_from) -> set[date]:
    """Kanola çiçeklenmesi: sarılık indeksi (NDYI) sezon tabanının belirgin üstünde."""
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
    """`obs`: optical.series.Observation listesi (sırasız olabilir), `ks_by_day`: FAO-56 Ks."""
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

    # --- su: referans NEDENSEL kurulur: her gün yalnızca kendinden ÖNCEKİ, FAO-56'da stressiz ve
    # uydunun da normal bulduğu günlerle karşılaştırılır. Böylece kuru günler referansı kendine
    # çekmez ve hesap, sistemin her gün gerçekte çalıştığı biçimle (geleceği bilmeden) aynıdır.
    ref: list = []

    prev_dry = False
    history: list = []          # yaprak değerlendirmesi için önceki değerlendirilebilir gözlemler
    for a, o in evaluable:
        # --- yapraklar: önceki gözlemlerin medyanına göre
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
