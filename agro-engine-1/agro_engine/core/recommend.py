"""Irrigation recommendation: advances the water balance from today's state towards the forecast days
without irrigation; finds the first day on which the `decision.decide` rule says "irrigate"
and recommends the amount that brings the root zone to field capacity on that day.
If there is rain in the forecast, irrigation is postponed; if ripening is near, it is stopped.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, replace
from datetime import date

from ..config import EFFICIENCY
from .decision import decide
from .water_balance import DayInput, WaterBalance


@dataclass
class Recommendation:
    action: str            # "sula" | "bekle" | "sezon_disi" | "kesildi"
    reason: str            # "stres" | "yaklasan_stres" | "yagmur_bekleniyor" | "gerek_yok" | "sezon_disi" | "kesildi"
    day: date | None       # day to irrigate
    net_mm: float          # water that must enter the root zone
    gross_mm: float        # water to apply, given the efficiency
    dr_mm: float           # estimated depletion on that day
    raw_mm: float
    taw_mm: float
    message: str
    expected_rain_mm: float = 0.0   # expected rain that is the reason for postponing


def _gross(net: float, method: str) -> float:
    return net / EFFICIENCY[method]


def _dry(d: DayInput) -> DayInput:
    """Forecast day, without irrigation (the recommendation itself looks for the irrigation)."""
    return replace(d, irrigation=0.0)


def _fc(forecast: list[DayInput], start: int) -> list[tuple[float, float]]:
    return [(d.precip, d.et0) for d in forecast[start:]]


def recommend(balance: WaterBalance, forecast: list[DayInput],
              method: str = "damla") -> Recommendation:
    """`balance` must be processed up to today; `forecast` starts from tomorrow."""
    if not balance.history:
        raise ValueError("Önce geçmiş günler işlenmeli")
    crop = balance.field.crop
    today = balance.history[-1]

    d0 = decide(today, crop, _fc(forecast, 0))
    if d0.reason == "sezon_disi":
        return Recommendation("sezon_disi", "sezon_disi", None, 0, 0, today.dr, today.raw,
                              today.taw, "Ürün sezonu dışında.")
    if d0.reason == "kesildi":
        return Recommendation("kesildi", "kesildi", None, 0, 0, today.dr, today.raw, today.taw,
                              "Ürün olgunlaşmaya giriyor; bu sezon için sulamayı kesebilirsin.")
    if d0.irrigate:
        net = d0.net_mm
        return Recommendation(
            "sula", "stres", today.day, net, _gross(net, method), today.dr, today.raw, today.taw,
            f"Bitki su stresinde: bugün net {net:.0f} mm "
            f"({method} ile yaklaşık {_gross(net, method):.0f} mm) sula.")
    if d0.reason == "yagmur_bekleniyor":
        return Recommendation(
            "bekle", "yagmur_bekleniyor", None, 0, 0, today.dr, today.raw, today.taw,
            f"Bitki suya ihtiyaç duymaya başladı ama önümüzdeki günlerde "
            f"~{d0.expected_rain_mm:.0f} mm yağış bekleniyor; sulamayı ertele.",
            d0.expected_rain_mm)

    sim = copy.deepcopy(balance)
    for i, d in enumerate(forecast):
        s = sim.step(_dry(d))
        dec = decide(s, crop, _fc(forecast, i + 1))
        if dec.reason in ("sezon_disi", "kesildi"):
            break
        if dec.irrigate:
            net = dec.net_mm
            days = (s.day - today.day).days
            return Recommendation(
                "sula", "yaklasan_stres", s.day, net, _gross(net, method), s.dr, s.raw, s.taw,
                f"{days} gün sonra ({s.day:%d.%m}) net {net:.0f} mm "
                f"({method} ile yaklaşık {_gross(net, method):.0f} mm) sula.")

    horizon = forecast[-1].day if forecast else today.day
    return Recommendation(
        "bekle", "gerek_yok", None, 0, 0, today.dr, today.raw, today.taw,
        f"{horizon:%d.%m} tarihine kadar sulama gerekmiyor "
        f"(tükenme {today.dr:.0f} / eşik {today.raw:.0f} mm).")


def amount_on(balance: WaterBalance, forecast: list[DayInput], day: date,
              method: str = "damla") -> tuple[float, float]:
    """For a rotation (turn-based) system: if irrigation can only be done on day `day`,
    the (net, gross) amount that must be applied on that day."""
    sim = copy.deepcopy(balance)
    dr = sim.dr or 0.0
    for d in forecast:
        if d.day > day:
            break
        dr = sim.step(_dry(d)).dr
    return dr, _gross(dr, method)
