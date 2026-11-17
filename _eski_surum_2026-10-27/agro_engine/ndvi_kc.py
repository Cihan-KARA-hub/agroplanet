"""Uydu NDVI serisinden günlük Kc (Faz 2, ilk sürüm).

Yöntem: NDVI'dan bitki örtüsü oranı (fc) hesaplanır, Kc tablo değerleri
arasında bu orana göre ölçeklenir:

    fc = (NDVI - NDVI_toprak) / (NDVI_tam - NDVI_toprak),  [0, 1] aralığına kırpılır
    Kc = Kc_taban + (Kc_mid - Kc_taban) * fc

Kc_taban: olgunlaşma dönemine kadar Kc_ini (çıplak toprak buharlaşması),
olgunlaşmada Kc_end. Böylece seyrek ekilmiş, geç gelişen ya da dolu yemiş
bir tarlada Kc, tablodaki "ideal tarla" değerinin altına iner.

Gözlemler arası doğrusal interpolasyon yapılır. Bir günün en yakın uydu
gözlemine uzaklığı `max_gap_days`'i aşarsa o gün tablo Kc'si kullanılır.
Kullanılan sabitler genel değerlerdir; tarla verisiyle kalibre edilmelidir.
"""
from __future__ import annotations

import csv
from datetime import date, timedelta

from .crops import Crop, days_after_planting, kc_on_day

NDVI_SOIL = 0.15
NDVI_FULL = 0.80
MAX_GAP_DAYS = 20


def load_ndvi_csv(path: str) -> list[tuple[date, float]]:
    """Uydu betiğinin çıktısı: 'tarih' ve 'ndvi' sütunları; boş ndvi atlanır."""
    out = []
    with open(path, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            v = (row.get("ndvi") or "").strip()
            if v and v.lower() != "nan":
                out.append((date.fromisoformat(row["tarih"].strip()), float(v)))
    out.sort()
    return out


def drop_cloud_dips(obs: list[tuple[date, float]], dip: float = 0.15,
                    window_days: int = 12) -> list[tuple[date, float]]:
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


def ndvi_to_kc(ndvi: float, crop: Crop, dap: int,
               ndvi_soil: float = NDVI_SOIL, ndvi_full: float = NDVI_FULL) -> float:
    fc = (ndvi - ndvi_soil) / (ndvi_full - ndvi_soil)
    fc = min(1.0, max(0.0, fc))
    late = dap >= crop.l_ini + crop.l_dev + crop.l_mid
    base = crop.kc_end if late else crop.kc_ini
    return base + (crop.kc_mid - base) * fc


def kc_series(obs: list[tuple[date, float]], crop: Crop, planting: date, end: date,
              clean: bool = True, **kw) -> dict[date, float]:
    """Sezon içindeki her gün için NDVI tabanlı Kc; veri olmayan günler eksik."""
    if clean:
        obs = drop_cloud_dips(obs)
    daily = interpolate_daily(obs, planting, end, kw.pop("max_gap_days", MAX_GAP_DAYS))
    out = {}
    for day, v in daily.items():
        dap = days_after_planting(day, planting)
        if kc_on_day(crop, dap) == 0:
            continue
        out[day] = ndvi_to_kc(v, crop, dap, **kw)
    return out
