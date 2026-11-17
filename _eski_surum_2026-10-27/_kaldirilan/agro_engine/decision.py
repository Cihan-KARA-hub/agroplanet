"""Sulama kararı: canlı öneri ve geriye dönük test aynı kuralı kullanır.

Kurallar (sırayla):
  1. Ürün sezonu dışındaysa ya da sulama kesme gününü geçtiyse sulama yok.
  2. Kök bölgesindeki tükenme kolay alınabilir suyu (RAW) aşmadıysa sulama yok.
  3. Önümüzdeki `horizon_days` gün içinde beklenen etkili yağış, kapatılması
     gereken açığın en az `rain_cover_frac` kadarıysa sulama ertelenir.
  4. Aksi halde kök bölgesini tarla kapasitesine getirecek net su verilir.
"""
from __future__ import annotations

from dataclasses import dataclass

from .crops import Crop
from .water_balance import DayState

HORIZON_DAYS = 2       # tahmine ne kadar ileri bakılır
RAIN_COVER_FRAC = 0.5  # beklenen yağış açığın bu kadarını kapatıyorsa ertele


@dataclass
class Decision:
    irrigate: bool
    net_mm: float
    reason: str  # "sezon_disi" | "kesildi" | "gerek_yok" | "yagmur_bekleniyor" | "sula"
    expected_rain_mm: float = 0.0


def effective_rain(precip: float, et0: float) -> float:
    """Su dengesiyle aynı eşik: ET0'ın %20'sinden az yağış etkisiz."""
    return precip if precip >= 0.2 * et0 else 0.0


def decide(state: DayState, crop: Crop, forecast: list[tuple[float, float]] | None,
           horizon_days: int = HORIZON_DAYS,
           rain_cover_frac: float = RAIN_COVER_FRAC) -> Decision:
    """`state`: günün sonundaki durum. `forecast`: ertesi günden itibaren
    (yağış, ET0) çiftleri; None ise tahmin kullanılmaz."""
    if state.kc == 0:
        return Decision(False, 0.0, "sezon_disi")
    if state.dap > crop.irrigation_cutoff_dap:
        return Decision(False, 0.0, "kesildi")
    if not state.stressed:
        return Decision(False, 0.0, "gerek_yok")

    need = state.dr
    if forecast:
        rain = sum(effective_rain(p, e) for p, e in forecast[:horizon_days])
        if rain >= rain_cover_frac * need:
            return Decision(False, 0.0, "yagmur_bekleniyor", rain)
        return Decision(True, need, "sula", rain)
    return Decision(True, need, "sula")
