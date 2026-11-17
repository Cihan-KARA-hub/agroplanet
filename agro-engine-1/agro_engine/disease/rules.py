"""Hava verisine dayalı hastalık riski (kışlık buğday ve arpa), ilk sürüm.

Uydu hastalığı teşhis edemez; ama çoğu yaprak ve başak hastalığı belirli sıcaklık
ve yaprak ıslaklığı koşullarında enfeksiyon yapar. Bu modül saatlik hava verisinden
"enfeksiyona uygun gün"leri sayar ve son 14 gündeki birikimden risk seviyesi çıkarır.

Kurallar literatürdeki genel eşiklerin basitleştirilmiş hâlidir; YAKLAŞIKTIR ve
yerel gözlemle (tarlada görülen hastalık, ilaçlama tarihleri, il müdürlüğü
tahmin-uyarı bültenleri) kalibre edilmelidir. Tek başına ilaçlama kararı için
kullanılmamalı; "tarlaya bak" uyarısı olarak tasarlanmıştır.

Yaprak ıslaklığı yaklaşımı: bir saat, bağıl nem >= %90 ise ya da o saatte
>= 0.1 mm yağış varsa "ıslak" sayılır.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

WET_RH = 90.0
WET_RAIN = 0.1


@dataclass
class Hour:
    time: datetime
    temp: float     # °C
    rh: float       # %
    precip: float   # mm


@dataclass
class Disease:
    key: str
    name: str
    crops: tuple[str, ...]
    months: tuple[int, ...]        # risk aranacak aylar
    note: str


DISEASES = [
    Disease("sari_pas", "Sarı pas", ("bugday", "arpa"), (3, 4, 5),
            "Serin ve ıslak geceler: en az 6 saat kesintisiz ıslaklık, 7–15 °C."),
    Disease("kahverengi_pas", "Kahverengi pas", ("bugday",), (4, 5, 6),
            "Ilık ve ıslak: en az 6 saat kesintisiz ıslaklık, 15–25 °C."),
    Disease("septoria", "Septorya yaprak lekesi", ("bugday",), (3, 4, 5, 6),
            "Yağmur sıçraması ile yayılır: >= 1 mm yağışlı ve 48 saatte en az 20 saat ıslak, 10–25 °C."),
    Disease("yaprak_lekesi", "Arpa yaprak lekeleri (ağ, çizgi, rinkosporyum)", ("arpa",), (3, 4, 5),
            "Yağışlı ve serin: >= 1 mm yağışlı ve 48 saatte en az 20 saat ıslak, 8–22 °C."),
    Disease("basak_yanikligi", "Başak yanıklığı (Fusarium)", ("bugday", "arpa"), (5, 6),
            "Yalnızca çiçeklenme döneminde: >= 1 mm yağış ya da en az 12 saat ıslaklık, ortalama 15–30 °C."),
]


def is_wet(h: Hour) -> bool:
    return h.rh >= WET_RH or h.precip >= WET_RAIN


def by_day(hours: list[Hour]) -> dict[date, list[Hour]]:
    out: dict[date, list[Hour]] = {}
    for h in hours:
        out.setdefault(h.time.date(), []).append(h)
    return out


def longest_wet_run(hours: list[Hour], tmin: float, tmax: float) -> int:
    """Sıcaklığı [tmin, tmax] aralığında kalan en uzun kesintisiz ıslak saat sayısı."""
    best = run = 0
    for h in hours:
        if is_wet(h) and tmin <= h.temp <= tmax:
            run += 1
            best = max(best, run)
        else:
            run = 0
    return best


def favourable_days(hours: list[Hour], disease: Disease,
                    flowering: tuple[date, date] | None = None) -> dict[date, bool]:
    """Her gün için: bu hastalık için enfeksiyona uygun mu?"""
    days = by_day(hours)
    keys = sorted(days)
    out: dict[date, bool] = {}
    for i, d in enumerate(keys):
        hs = days[d]
        ok = False
        if d.month in disease.months:
            mean_t = sum(h.temp for h in hs) / len(hs)
            rain = sum(h.precip for h in hs)
            if disease.key == "sari_pas":
                # gece ıslaklığı gün sınırını aşar: önceki günün akşamını da kat
                prev = days.get(d - timedelta(days=1), [])[-6:]
                ok = longest_wet_run(prev + hs, 7, 15) >= 6
            elif disease.key == "kahverengi_pas":
                prev = days.get(d - timedelta(days=1), [])[-6:]
                ok = longest_wet_run(prev + hs, 15, 25) >= 6
            elif disease.key in ("septoria", "yaprak_lekesi"):
                lo, hi = (10, 25) if disease.key == "septoria" else (8, 22)
                nxt = days.get(d + timedelta(days=1), [])
                wet48 = sum(1 for h in hs + nxt if is_wet(h))
                ok = rain >= 1.0 and wet48 >= 20 and lo <= mean_t <= hi
            elif disease.key == "basak_yanikligi":
                in_window = flowering is None or flowering[0] <= d <= flowering[1]
                wet_h = sum(1 for h in hs if is_wet(h))
                ok = in_window and (rain >= 1.0 or wet_h >= 12) and 15 <= mean_t <= 30
        out[d] = ok
    return out


def risk_levels(fav: dict[date, bool], window: int = 14, high: int = 4,
                medium: int = 2) -> dict[date, str]:
    """Son `window` gündeki uygun gün sayısından risk: 'yüksek' | 'orta' | 'düşük'."""
    keys = sorted(fav)
    out = {}
    for i, d in enumerate(keys):
        n = sum(1 for k in keys[max(0, i - window + 1):i + 1] if fav[k])
        out[d] = "yüksek" if n >= high else "orta" if n >= medium else "düşük"
    return out


def high_periods(levels: dict[date, str], level: str = "yüksek") -> list[tuple[date, date]]:
    """Ardışık 'yüksek' günleri dönemlere birleştirir."""
    periods, start, prev = [], None, None
    for d in sorted(levels):
        if levels[d] == level:
            if start is None:
                start = d
            prev = d
        elif start is not None:
            periods.append((start, prev))
            start = None
    if start is not None:
        periods.append((start, prev))
    return periods


def flowering_from_ndvi(obs: list[tuple[date, float]]) -> tuple[date, date] | None:
    """Tahılda NDVI genelde sapa kalkma–başaklanma civarında zirve yapar; çiçeklenme
    bundan sonra gelir. Pencere: zirveden 7 gün sonra başlar, 35 gün sonrasına kadar.
    Zirve düzlüğü (zirvenin 0.02 yakınındaki son gözlem) esas alınır, çünkü gür
    bitkide NDVI haftalarca aynı seviyede kalabilir."""
    spring = [(d, v) for d, v in obs if d.month in (3, 4, 5, 6) and 0 <= v <= 1]
    if not spring:
        return None
    top = max(v for _, v in spring)
    plateau_start = min(d for d, v in spring if v >= top - 0.02)
    return plateau_start + timedelta(days=7), plateau_start + timedelta(days=35)


@dataclass
class DiseaseResult:
    disease: Disease
    favourable: dict[date, bool]          # gün -> enfeksiyona uygun mu
    levels: dict[date, str]               # gün -> 'yüksek' | 'orta' | 'düşük'
    periods: list[tuple[date, date]]      # yüksek riskli dönemler


def analyse(hours: list[Hour], crop: str, flowering=None) -> dict[str, DiseaseResult]:
    """Ürüne uygun her hastalık için günlük risk; anahtar hastalık kodu."""
    res = {}
    for dz in DISEASES:
        if crop not in dz.crops:
            continue
        fav = favourable_days(hours, dz, flowering)
        lv = risk_levels(fav)
        res[dz.key] = DiseaseResult(dz, fav, lv, high_periods(lv))
    return res
