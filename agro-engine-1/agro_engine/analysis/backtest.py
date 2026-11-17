"""Geçmiş bir sezonu yeniden oynatır: gerçek sulamalarla su dengesi ve modelin kendi
başına önereceği sulama takvimi. Dosya ve ağ bilmez; hava verisini çağıran verir.

Hava tahmini: model, sulama kararını verirken varsayılan olarak sonraki günlerin
GERÇEKLEŞEN yağışını "tahmin" olarak görür (forecast="mukemmel"). Bu, gerçek
tahminden iyimserdir; tahminsiz kıyas için forecast="yok".
"""
from __future__ import annotations

from dataclasses import dataclass, field as dc_field
from datetime import date

from ..config import HORIZON_DAYS
from ..core.decision import decide
from ..core.water_balance import DayInput, DayState, Field, WaterBalance

# (gün, et0 mm, yağış mm) ya da (gün, et0, yağış, u2 m/s, RHmin %)
WeatherDay = tuple


@dataclass
class SimResult:
    history: list[DayState]
    postponed: list[tuple[date, float]] = dc_field(default_factory=list)  # (gün, beklenen yağış)
    cutoff_day: date | None = None


def simulate(field: Field, weather: list[WeatherDay], irrigations: dict[date, float] | None,
             auto: bool, forecast: str = "mukemmel",
             end: date | None = None,
             kc_overrides: dict[date, float] | None = None) -> SimResult:
    """auto=True: model `decide` kuralıyla sular; sulama ertesi sabah yapılmış
    sayılır ve kök bölgesi tarla kapasitesine getirilir. `irrigations`: net mm."""
    days = [_day_input(w, (irrigations or {}).get(w[0], 0.0), (kc_overrides or {}).get(w[0]))
            for w in weather if not end or w[0] <= end]
    wb = WaterBalance(field)
    res = SimResult(wb.history)
    for i, d in enumerate(days):
        day = d.day
        s = wb.step(d)
        if not auto:
            continue
        fc = None
        if forecast == "mukemmel":
            fc = [(w.precip, w.et0) for w in days[i + 1:i + 1 + HORIZON_DAYS]]
        dec = decide(s, field.crop, fc)
        if dec.reason == "kesildi" and res.cutoff_day is None:
            res.cutoff_day = day
        if dec.reason == "yagmur_bekleniyor":
            res.postponed.append((day, dec.expected_rain_mm))
        if dec.irrigate:   # kök bölgesi tarla kapasitesine; ıslanan yüzey de doyar
            wb.dr = 0.0
            wb.de = 0.0
            wb.fw = field.irrigation_fw
            s.irrigation = dec.net_mm
            s.dr = 0.0
            s.de = 0.0
    return res


def _day_input(w: tuple, irrigation: float, kcb: float | None) -> DayInput:
    day, et0, rain = w[0], w[1], w[2]
    u2, rh = (w[3], w[4]) if len(w) >= 5 else (None, None)
    return DayInput(day, et0, rain, irrigation, kcb, u2, rh)


@dataclass
class SeasonSummary:
    eta_mm: float
    etm_mm: float
    effective_rain_mm: float
    irrigation_net_mm: float
    irrigation_count: int
    deep_percolation_mm: float
    stressed_days: int
    yield_ratio: float

    @property
    def missed_et_mm(self) -> float:
        return self.etm_mm - self.eta_mm


def summarise(res: SimResult, crop) -> SeasonSummary:
    from ..core.yield_response import yield_ratio
    h = res.history
    irr = [s for s in h if s.irrigation > 0]
    return SeasonSummary(
        eta_mm=sum(s.etc_adj for s in h), etm_mm=sum(s.etc for s in h),
        effective_rain_mm=sum(s.p_eff for s in h),
        irrigation_net_mm=sum(s.irrigation for s in irr), irrigation_count=len(irr),
        deep_percolation_mm=sum(s.dp for s in h),
        stressed_days=sum(1 for s in h if s.ks < 1 and s.in_season),
        yield_ratio=yield_ratio(h, crop))
