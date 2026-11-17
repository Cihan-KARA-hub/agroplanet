"""Sulama önerisi: bugünkü durumdan tahmin günlerine doğru su dengesini
sulamasız ilerletir; `decision.decide` kuralının "sula" dediği ilk günü
bulur ve o gün kök bölgesini tarla kapasitesine getirecek miktarı önerir.
Tahminde yakın yağış varsa sulama ertelenir, olgunlaşmaya yaklaşıldıysa kesilir.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import date

from .decision import decide
from .water_balance import DayInput, WaterBalance

# Tipik uygulama randımanları (yerel değerlerle değiştirilmeli)
EFFICIENCY = {"damla": 0.90, "yagmurlama": 0.75, "salma": 0.60}


@dataclass
class Recommendation:
    action: str            # "sula" | "bekle" | "sezon_disi" | "kesildi"
    day: date | None       # sulanacak gün
    net_mm: float          # kök bölgesine girmesi gereken su
    gross_mm: float        # randımana göre verilecek su
    dr_mm: float           # o günkü tahmini tükenme
    raw_mm: float
    taw_mm: float
    message: str


def _gross(net: float, method: str) -> float:
    return net / EFFICIENCY[method]


def _fc(forecast: list[DayInput], start: int) -> list[tuple[float, float]]:
    return [(d.precip, d.et0) for d in forecast[start:]]


def recommend(balance: WaterBalance, forecast: list[DayInput],
              method: str = "damla") -> Recommendation:
    """`balance` bugüne kadar işlenmiş olmalı; `forecast` yarından itibaren."""
    if not balance.history:
        raise ValueError("Önce geçmiş günler işlenmeli")
    crop = balance.field.crop
    today = balance.history[-1]

    d0 = decide(today, crop, _fc(forecast, 0))
    if d0.reason == "sezon_disi":
        return Recommendation("sezon_disi", None, 0, 0, today.dr, today.raw,
                              today.taw, "Ürün sezonu dışında.")
    if d0.reason == "kesildi":
        return Recommendation("kesildi", None, 0, 0, today.dr, today.raw, today.taw,
                              "Ürün olgunlaşmaya giriyor; bu sezon için sulamayı kesebilirsin.")
    if d0.irrigate:
        net = d0.net_mm
        return Recommendation(
            "sula", today.day, net, _gross(net, method), today.dr, today.raw, today.taw,
            f"Bitki su stresinde: bugün net {net:.0f} mm "
            f"({method} ile yaklaşık {_gross(net, method):.0f} mm) sula.")
    if d0.reason == "yagmur_bekleniyor":
        return Recommendation(
            "bekle", None, 0, 0, today.dr, today.raw, today.taw,
            f"Bitki suya ihtiyaç duymaya başladı ama önümüzdeki günlerde "
            f"~{d0.expected_rain_mm:.0f} mm yağış bekleniyor; sulamayı ertele.")

    sim = copy.deepcopy(balance)
    for i, d in enumerate(forecast):
        s = sim.step(DayInput(d.day, d.et0, d.precip, 0.0, d.kc_override))
        dec = decide(s, crop, _fc(forecast, i + 1))
        if dec.reason in ("sezon_disi", "kesildi"):
            break
        if dec.irrigate:
            net = dec.net_mm
            days = (s.day - today.day).days
            return Recommendation(
                "sula", s.day, net, _gross(net, method), s.dr, s.raw, s.taw,
                f"{days} gün sonra ({s.day:%d.%m}) net {net:.0f} mm "
                f"({method} ile yaklaşık {_gross(net, method):.0f} mm) sula.")

    horizon = forecast[-1].day if forecast else today.day
    return Recommendation(
        "bekle", None, 0, 0, today.dr, today.raw, today.taw,
        f"{horizon:%d.%m} tarihine kadar sulama gerekmiyor "
        f"(tükenme {today.dr:.0f} / eşik {today.raw:.0f} mm).")


def amount_on(balance: WaterBalance, forecast: list[DayInput], day: date,
              method: str = "damla") -> tuple[float, float]:
    """Nöbet sistemi için: sulama ancak `day` gününde yapılabiliyorsa,
    o gün verilmesi gereken (net, brüt) miktar."""
    sim = copy.deepcopy(balance)
    dr = sim.dr or 0.0
    for d in forecast:
        if d.day > day:
            break
        dr = sim.step(DayInput(d.day, d.et0, d.precip, 0.0, d.kc_override)).dr
    return dr, _gross(dr, method)
