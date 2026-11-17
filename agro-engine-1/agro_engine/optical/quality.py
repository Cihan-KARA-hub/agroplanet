"""Görüntü kalitesi: bulut maskesinin (SCL) kaçırdığı pus, ince bulut ve kar."""
from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from ..config import (HAZE_VEGETATED_NDVI, HAZE_WINDOW_DAYS, MAX_AOT, MAX_BLUE,
                      MAX_BLUE_RISE)

if TYPE_CHECKING:
    from .series import Observation


def flag_haze(obs: "list[Observation]", max_aot: float = MAX_AOT,
              max_rise: float = MAX_BLUE_RISE, window: int = HAZE_WINDOW_DAYS) -> list:
    """Puslu tarihleri işaretler. Üç kural:
      1. Tarla medyan AOT > max_aot (aerosol / pus)
      2. Mavi yansıma > MAX_BLUE (kar ya da kalın pus; SCL bazen kaçırıyor)
      3. Bitki örtüsü dönemindeyse (komşu günlerin NDVI medyanı > 0.3) mavi yansıma
         ±window gün içindeki diğer günlerin medyanından max_rise kadar yüksek.
         Çıplak toprakta ve hasattan sonra anız kururken mavi doğal olarak arttığı için
         bu kural o dönemde uygulanmaz.
    Puslu tarihin indeksleri boşaltılır (seri, düşüş tespiti ve Kc bu tarihi kullanmaz).
    İşaretlenen tarihleri döner."""
    flagged = []
    ok = [o for o in obs if o.usable]
    for o in ok:
        reason = None
        if o.aot is not None and o.aot > max_aot:
            reason = f"AOT {o.aot:.2f}"
        elif o.blue is not None and o.blue > MAX_BLUE:
            reason = f"kar/kalın pus, mavi {o.blue:.2f}"
        elif o.blue is not None:
            near = [p for p in ok if p is not o and p.blue is not None and p.usable
                    and abs((p.day - o.day).days) <= window]
            vegetated = len(near) >= 2 and float(np.median([p.ndvi for p in near])) > HAZE_VEGETATED_NDVI
            if vegetated:
                rise = o.blue - float(np.median([p.blue for p in near]))
                if rise > max_rise:
                    reason = f"mavi +{rise:.3f}"
        if reason:
            o.hazy = True
            o.note = reason
            o.clear_indices()
            flagged.append(o.day)
    return flagged
