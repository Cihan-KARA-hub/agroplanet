"""Su açığından verim kaybı (FAO-33)."""
from __future__ import annotations

from .crops import Crop
from .water_balance import DayState


def yield_ratio(hist: list[DayState], crop: Crop) -> float:
    """1 - Ya/Ym = Ky (1 - ETa/ETm). Sezon toplamı, yaklaşık: hangi dönemde susuz
    kalındığı ayrıca ağırlıklandırılmaz."""
    etm = sum(s.etc for s in hist)
    eta = sum(s.etc_adj for s in hist)
    if etm == 0:
        return 1.0
    return max(0.0, 1 - crop.ky * (1 - eta / etm))
