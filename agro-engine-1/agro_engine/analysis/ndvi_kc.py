"""Uydu NDVI serisinden günlük temel bitki katsayısı Kcb (FAO-56 çift katsayılı yöntem).

Uydu yeşilliği bitkinin terlemesini gösterir, topraktan buharlaşmayı göstermez; bu yüzden
NDVI'dan Kc değil Kcb türetilir, buharlaşma (Ke) su dengesinde ayrıca hesaplanır.

Yöntem (Allen ve Pereira 2009, FAO-56'nın örtü oranından Kcb yaklaşımı):

    fc  = (NDVI - NDVI_toprak) / (NDVI_tam - NDVI_toprak)          [0, 1]
    Kd  = min(1, ML · fc, fc^(1 / (1 + h)))                          yoğunluk katsayısı
    h   = o günkü bitki boyu ≈ olgun boy · fc
    Kcb = Kc_min + Kd · (Kcb_tam - Kc_min)

ML = 1.5–2.0: tam örtüye varmadan önce yaprak alanının terlemeyi taşıma oranı.
Kcb_tam: tam örtüde Kcb (tablodaki Kcb_mid, iklim düzeltmeli). Böylece seyrek ekilmiş,
geç gelişen, dolu yemiş ya da sararan bir tarlada Kcb tablodaki "ideal tarla"nın altına iner.

Gözlemler arası doğrusal interpolasyon yapılır. Bir günün en yakın uydu gözlemine uzaklığı
`max_gap_days`'i aşarsa o gün tablo Kcb'si kullanılır.
"""
from __future__ import annotations

from datetime import date, timedelta

from ..config import CLOUD_DIP, CLOUD_DIP_WINDOW, KC_MAX_GAP_DAYS, KC_MIN, NDVI_FULL, NDVI_SOIL
from ..core.crops import Crop, days_after_planting, kcb_on_day

MAX_GAP_DAYS = KC_MAX_GAP_DAYS


def drop_cloud_dips(obs: list[tuple[date, float]], dip: float = CLOUD_DIP,
                    window_days: int = CLOUD_DIP_WINDOW) -> list[tuple[date, float]]:
    """Bulut maskesinden kaçan tekil düşüşleri atar: bir gözlem hem önceki
    hem sonraki gözlemden `dip` kadar düşükse ve ikisi de `window_days`
    içindeyse (yani kısa sürede geri toparlanıyorsa) şüphelidir.
    Kalıcı düşüşler (hasat, dolu) korunur, çünkü sonrasında toparlanma yoktur."""
    if len(obs) < 3:
        return list(obs)
    keep = [obs[0]]
    for i in range(1, len(obs) - 1):
        (d0, v0), (d1, v1), (d2, v2) = obs[i - 1], obs[i], obs[i + 1]
        short = (d2 - d0).days <= window_days
        if short and v0 - v1 > dip and v2 - v1 > dip:
            continue
        keep.append(obs[i])
    keep.append(obs[-1])
    return keep


def interpolate_daily(obs: list[tuple[date, float]], start: date, end: date,
                      max_gap_days: int = MAX_GAP_DAYS) -> dict[date, float]:
    """Gözlemler arası doğrusal; serinin dışında ya da uzun boşlukta değer yok."""
    out: dict[date, float] = {}
    if not obs:
        return out
    for (d0, v0), (d1, v1) in zip(obs, obs[1:]):
        span = (d1 - d0).days
        for k in range(span):
            day = d0 + timedelta(days=k)
            if day < start or day > end:
                continue
            if min(k, span - k) > max_gap_days:
                continue
            out[day] = v0 + (v1 - v0) * k / span
    last_d, last_v = obs[-1]
    if start <= last_d <= end:
        out[last_d] = last_v
    return out


#: Yoğunluk katsayısındaki ML (Allen ve Pereira 2009: 1.5–2.0).
ML = 2.0


def ndvi_to_kcb(ndvi: float, crop: Crop,
                ndvi_soil: float = NDVI_SOIL, ndvi_full: float = NDVI_FULL) -> float:
    fc = min(1.0, max(0.0, (ndvi - ndvi_soil) / (ndvi_full - ndvi_soil)))
    # h: o günkü bitki boyu (genç bitki kısa); örtüyle birlikte büyüdüğü varsayılır
    h = max(0.05, crop.height_m * fc)
    kd = min(1.0, ML * fc, fc ** (1 / (1 + h))) if fc > 0 else 0.0
    return KC_MIN + kd * (crop.kcb_mid - KC_MIN)


def kcb_series(obs: list[tuple[date, float]], crop: Crop, planting: date, end: date,
               clean: bool = True, **kw) -> dict[date, float]:
    """Sezon içindeki her gün için NDVI tabanlı Kcb; veri olmayan günler eksik.
    `crop` iklim düzeltmesi yapılmış ürün olmalı (Kcb_tam = Kcb_mid)."""
    if clean:
        obs = drop_cloud_dips(obs)
    daily = interpolate_daily(obs, planting, end, kw.pop("max_gap_days", MAX_GAP_DAYS))
    out = {}
    for day, v in daily.items():
        if kcb_on_day(crop, days_after_planting(day, planting)) == 0:
            continue
        out[day] = ndvi_to_kcb(v, crop, **kw)
    return out


#: Tahmin günlerinde uydu/tablo oranının sınırları (tek bir kötü gözlem öneriyi uçurmasın).
FORECAST_RATIO_RANGE = (0.3, 1.5)


def forecast_kcb(crop: Crop, planting: date, last_day: date, last_kcb: float,
                 days: list[date]) -> dict[date, float]:
    """Tahmin günleri için Kcb: son gerçek günün uydu Kcb'sinin tablo Kcb'sine oranı korunur.

    Geçmiş günler uydudan gelen Kcb ile hesaplanırken tahmin günlerinde tabloya geçmek,
    öneriyi bir anda farklı bir tarla varsayar hâle getirir (seyrek bir tarlada ihtiyaç
    birden artar). Oranı taşımak tarlanın kendi durumunu korur, tablonun eğrisini izler.
    """
    base = kcb_on_day(crop, days_after_planting(last_day, planting))
    lo, hi = FORECAST_RATIO_RANGE
    ratio = min(hi, max(lo, last_kcb / base)) if base > 0 else 1.0
    return {d: kcb_on_day(crop, days_after_planting(d, planting)) * ratio for d in days}
