"""Zaman serisi aykırı değer filtresi: bulut maskesinin ve pus filtresinin kaçırdığı
tek günlük düşüşleri ayıklar.

Fikir: bulut kalıntısı (ince bulut, gölge) bir tarihin NDVI'ını düşürür ama bir sonraki
temiz görüntüde seri eski seviyesine döner. Gerçek olaylar (dolu, hasat, olgunlaşma, sel) ise
kalıcıdır: düşüşten sonraki gözlemler de düşük kalır. Bu yüzden bir gözlem ancak
  1. önceki ve sonraki temiz gözlemin arasına çizilen doğrunun belirgin biçimde altındaysa ve
  2. iki komşusunun da kendisinden en az `min_dip / 2` yüksek olduğu "çukur" ise
aykırı sayılır. İkinci koşul, hızlı yeşerme ve olgunlaşma eğimlerinin yanlışlıkla
ayıklanmasını önler.

Eşik, serinin kendi gürültüsünden (artıkların MAD'ı; adayın kendisi ve komşuları hariç) ve
`min_dip` tabanından gelir.
Ardışık iki bulutlu gün için en belirgin çukur önce ayıklanır, seri yeniden değerlendirilir.

Sınırlar (bilerek):
  - Serinin son gözlemi değerlendirilemez (sonrası yok); en son gözlem henüz doğrulanmamış sayılmalı.
  - Her iki tarafta komşusu `max_gap` günden uzaksa değerlendirilmez.
  - Gerçek ama tek gözlemlik ve hemen toparlanan bir düşüş (kısa süreli su baskını) bulutla ayırt
    edilemez ve ayıklanır.
Kararı yalnızca NDVI verir; işaretlenen gözlemin bütün indeksleri boşaltılır.
"""
from __future__ import annotations

from datetime import date

import numpy as np

from ..config import OUTLIER_MAX_GAP_DAYS, OUTLIER_MIN_DIP, OUTLIER_SIGMA_MIN, OUTLIER_Z


def _residuals(pts: list, max_gap: int) -> list[tuple]:
    """Her iç gözlem için (sıra, gözlem, komşular arası doğruya göre artık, komşulardan en az
    ne kadar düşük, komşulardan en az ne kadar yüksek)."""
    out = []
    for i in range(1, len(pts) - 1):
        a, o, b = pts[i - 1], pts[i], pts[i + 1]
        g0, g1 = (o.day - a.day).days, (b.day - o.day).days
        if g0 > max_gap or g1 > max_gap:
            continue
        expected = a.ndvi + g0 / (g0 + g1) * (b.ndvi - a.ndvi)
        out.append((i, o, o.ndvi - expected,
                    min(a.ndvi, b.ndvi) - o.ndvi, o.ndvi - max(a.ndvi, b.ndvi)))
    return out


def _sigma(residuals: list[float], sigma_min: float) -> float:
    if len(residuals) < 5:
        return sigma_min
    r = np.asarray(residuals)
    return max(1.4826 * float(np.median(np.abs(r - np.median(r)))), sigma_min)


def flag_outliers(obs: list, min_dip: float = OUTLIER_MIN_DIP, z: float = OUTLIER_Z,
                  sigma_min: float = OUTLIER_SIGMA_MIN, max_gap: int = OUTLIER_MAX_GAP_DAYS,
                  side: str = "low") -> list[date]:
    """NDVI serisindeki geçici çukurları (`side="both"` ise tepeleri de) işaretler ve indekslerini
    boşaltır. İşaretlenen tarihleri döner."""
    flagged: list[date] = []
    while True:
        pts = sorted((o for o in obs if o.usable), key=lambda o: o.day)
        res = _residuals(pts, max_gap)
        if not res:
            break
        cand = []
        for i, o, r, below, above in res:
            # Bir çukur kendi artığını ve iki komşusunun artığını bozar; gürültüyü hesaplarken
            # bu üçünü hariç tut, yoksa çukur kendi eşiğini yükseltip saklanır.
            noise = _sigma([rj for j, _, rj, _, _ in res if abs(j - i) > 1], sigma_min)
            limit = max(min_dip, z * noise)
            if ((r <= -limit and below >= min_dip / 2)
                    or (side == "both" and r >= limit and above >= min_dip / 2)):
                cand.append((abs(r), o, r))
        if not cand:
            break
        _, worst, r = max(cand, key=lambda c: c[0])
        worst.outlier = True
        worst.note = f"aykırı değer: NDVI komşu günlere göre {r:+.2f}"
        worst.clear_indices()
        flagged.append(worst.day)
    return sorted(flagged)
