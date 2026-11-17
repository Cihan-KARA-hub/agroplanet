"""Geçmiş bir sezonu yeniden oynatır: gerçek sulamalarla su dengesi ve
modelin kendi başına önereceği sulama takvimi, yan yana.

Örnek (2026 ayçiçeği):
    python -m agro_engine.backtest --lat 40.761196 --lon 35.478364 \\
        --crop aycicegi --planting 2026-04-04 --end 2026-08-15 \\
        --soil kumlu_tin --method salma --irrigations sulamalar.csv \\
        --normal-yield 400

Kışlık buğday / arpa için ekim tarihi sonbahardadır, ör. --planting 2025-10-25.

sulamalar.csv:  tarih,mm   (ör. 2026-06-12,40)  — tarlaya verilen brüt su
Çevrimdışı çalıştırmak için --weather-csv (tarih,et0,yagis) verilebilir.

Hava tahmini: model, sulama kararını verirken varsayılan olarak sonraki günlerin
GERÇEKLEŞEN yağışını "tahmin" olarak görür (--forecast mukemmel). Bu, gerçek
tahminden iyimserdir; tahminsiz kıyas için --forecast yok.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass, field as dc_field
from datetime import date, timedelta

from .crops import CROPS, Crop
from .decision import HORIZON_DAYS, decide
from .recommend import EFFICIENCY
from .soils import SOILS
from .water_balance import DayInput, DayState, Field, WaterBalance


@dataclass
class SimResult:
    history: list[DayState]
    postponed: list[tuple[date, float]] = dc_field(default_factory=list)  # (gün, beklenen yağış)
    cutoff_day: date | None = None


def load_irrigations(path: str | None, method: str) -> dict[date, float]:
    """Brüt su miktarını randımanla nete çevirir."""
    if not path:
        return {}
    out: dict[date, float] = {}
    with open(path, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            d = date.fromisoformat(row["tarih"].strip())
            out[d] = out.get(d, 0.0) + float(row["mm"]) * EFFICIENCY[method]
    return out


def load_weather(args) -> list[tuple[date, float, float]]:
    if args.weather_csv:
        with open(args.weather_csv, encoding="utf-8-sig") as f:
            return [(date.fromisoformat(r["tarih"]), float(r["et0"]), float(r["yagis"]))
                    for r in csv.DictReader(f)]
    from .openmeteo import fetch_history
    # tahmin penceresi sezon sonunu da görebilsin diye birkaç gün fazla çek
    end = args.end + timedelta(days=HORIZON_DAYS)
    return [(w.day, w.et0, w.precip)
            for w in fetch_history(args.lat, args.lon, args.planting, end)]


def simulate(field: Field, weather, irrigations: dict[date, float] | None,
             auto: bool, forecast: str = "mukemmel",
             end: date | None = None,
             kc_overrides: dict[date, float] | None = None) -> SimResult:
    """auto=True: model `decide` kuralıyla sular; sulama ertesi sabah yapılmış
    sayılır ve kök bölgesi tarla kapasitesine getirilir."""
    wb = WaterBalance(field)
    res = SimResult(wb.history)
    for i, (day, et0, rain) in enumerate(weather):
        if end and day > end:
            break
        irr = (irrigations or {}).get(day, 0.0)
        s = wb.step(DayInput(day, et0, rain, irr, (kc_overrides or {}).get(day)))
        if not auto:
            continue
        fc = None
        if forecast == "mukemmel":
            fc = [(p, e) for _, e, p in weather[i + 1:i + 1 + HORIZON_DAYS]]
        dec = decide(s, field.crop, fc)
        if dec.reason == "kesildi" and res.cutoff_day is None:
            res.cutoff_day = day
        if dec.reason == "yagmur_bekleniyor":
            res.postponed.append((day, dec.expected_rain_mm))
        if dec.irrigate:
            wb.dr = 0.0
            s.irrigation = dec.net_mm
            s.dr = 0.0
    return res


def yield_ratio(hist: list[DayState], crop: Crop) -> float:
    """FAO-33: 1 - Ya/Ym = Ky (1 - ETa/ETm). Sezon toplamı, yaklaşık."""
    etm = sum(s.etc for s in hist)
    eta = sum(s.etc_adj for s in hist)
    if etm == 0:
        return 1.0
    return max(0.0, 1 - crop.ky * (1 - eta / etm))


def summarise(name: str, res: SimResult, method: str, crop: Crop,
              normal_yield: float | None) -> None:
    hist = res.history
    irr = [s for s in hist if s.irrigation > 0]
    stressed = sum(1 for s in hist if s.ks < 1 and s.kc > 0)
    etm = sum(s.etc for s in hist)
    eta = sum(s.etc_adj for s in hist)
    print(f"\n== {name} ==")
    print(f"  Bitki su tüketimi (ETc):  {eta:6.0f} mm  (ihtiyacın %{100 * eta / etm:.0f}'i)")
    print(f"  Etkili yağış:             {sum(s.p_eff for s in hist):6.0f} mm")
    net = sum(s.irrigation for s in irr)
    print(f"  Sulama (net / brüt):      {net:6.0f} / {net / EFFICIENCY[method]:.0f} mm, {len(irr)} kez")
    print(f"  Derine kaçan su:          {sum(s.dp for s in hist):6.0f} mm")
    print(f"  Stresli gün:              {stressed:6d}  (kaçırılan ET {etm - eta:.0f} mm)")
    yr = yield_ratio(hist, crop)
    if normal_yield:
        print(f"  Tahmini verim:            {yr * normal_yield:6.0f} kg/da  (normalin %{yr * 100:.0f}'i)")
    else:
        print(f"  Tahmini verim:            normalin %{yr * 100:.0f}'i")
    for s in irr:
        print(f"    {s.day}  net {s.irrigation:5.1f} mm  (brüt {s.irrigation / EFFICIENCY[method]:5.1f})")
    for d, rain in res.postponed:
        print(f"    {d}  ertelendi: sonraki {HORIZON_DAYS} günde ~{rain:.0f} mm yağış")
    if res.cutoff_day:
        print(f"    {res.cutoff_day}  sulama kesildi (olgunlaşma)")


def parse_stages(text: str) -> tuple[int, int, int, int]:
    parts = [int(x) for x in text.split(",")]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("--stages dört sayı olmalı: baslangic,gelisme,orta,son")
    return tuple(parts)  # type: ignore[return-value]


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--lat", type=float)
    p.add_argument("--lon", type=float)
    p.add_argument("--crop", default="aycicegi", choices=CROPS)
    p.add_argument("--planting", type=date.fromisoformat, required=True)
    p.add_argument("--end", type=date.fromisoformat)
    p.add_argument("--stages", type=parse_stages,
                   help="Dönem uzunlukları (gün): baslangic,gelisme,orta,son — ör. 25,35,45,25")
    p.add_argument("--soil", default="tin", choices=SOILS)
    p.add_argument("--method", default="damla", choices=EFFICIENCY)
    p.add_argument("--irrigations")
    p.add_argument("--weather-csv")
    p.add_argument("--forecast", default="mukemmel", choices=["mukemmel", "yok"])
    p.add_argument("--normal-yield", type=float, help="Normal yıl verimi, kg/da")
    p.add_argument("--ndvi-csv", help="satellite/tarla_uydu.py seri çıktısı; Kc uydudan hesaplanır")
    p.add_argument("--initial-depletion", type=float, default=0.0,
                   help="Ekimde TAW'ın tükenmiş oranı (0 = toprak tarla kapasitesinde)")
    p.add_argument("--out", default="backtest.csv")
    args = p.parse_args(argv)

    crop = CROPS[args.crop]
    if args.stages:
        crop = crop.with_stages(*args.stages)
    if args.end is None:
        args.end = args.planting + timedelta(days=crop.season_length - 1)
    if not args.weather_csv and (args.lat is None or args.lon is None):
        p.error("--lat/--lon ya da --weather-csv gerekli")

    field = Field(crop, SOILS[args.soil], args.planting,
                  initial_depletion_frac=args.initial_depletion)
    weather = [w for w in load_weather(args) if w[0] >= args.planting]
    kc_sat = None
    if args.ndvi_csv:
        from .ndvi_kc import kc_series, load_ndvi_csv
        obs = load_ndvi_csv(args.ndvi_csv)
        kc_sat = kc_series(obs, crop, args.planting, args.end)
        print(f"Uydu: {len(obs)} NDVI gözlemi, sezonun {len(kc_sat)} gününde Kc uydudan "
              f"(kalan günler tablo değeri)")
    irr = load_irrigations(args.irrigations, args.method)
    actual = simulate(field, weather, irr, auto=False, end=args.end, kc_overrides=kc_sat)
    model = simulate(field, weather, None, auto=True, forecast=args.forecast, end=args.end,
                     kc_overrides=kc_sat)

    print(f"{crop.name}: sezon {crop.season_length} gün, sulama kesme ekimden "
          f"{crop.irrigation_cutoff_dap}. gün; tahmin: {args.forecast}")
    if crop.note:
        print(f"Not: {crop.note}")
    summarise("Gerçek sulamalarla", actual, args.method, crop, args.normal_yield)
    summarise("Modelin önerdiği takvim", model, args.method, crop, args.normal_yield)
    if kc_sat:
        table = simulate(field, weather, irr, auto=False, end=args.end)
        t_etc = sum(s.etc for s in table.history)
        s_etc = sum(s.etc for s in actual.history)
        print(f"\nKarşılaştırma: tablo Kc ile su ihtiyacı {t_etc:.0f} mm, uydu Kc ile "
              f"{s_etc:.0f} mm ({(s_etc - t_etc) / t_etc * 100:+.0f}%).")
        print("  Uydu, tarlanın tablodaki ideal tarladan ne kadar seyrek / gür olduğunu yansıtır.")

    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["tarih", "dap", "kc", "zr_m", "et0", "etc", "yagis_etkili",
                    "sulama_gercek", "dr_gercek", "raw", "taw", "ks_gercek",
                    "sulama_model", "dr_model", "ks_model", "kc_kaynak"])
        for a, m in zip(actual.history, model.history):
            w.writerow([a.day, a.dap, f"{a.kc:.2f}", f"{a.zr:.2f}", f"{a.et0:.2f}",
                        f"{a.etc:.2f}", f"{a.p_eff:.1f}", f"{a.irrigation:.1f}",
                        f"{a.dr:.1f}", f"{a.raw:.1f}", f"{a.taw:.1f}", f"{a.ks:.2f}",
                        f"{m.irrigation:.1f}", f"{m.dr:.1f}", f"{m.ks:.2f}",
                        "uydu" if kc_sat and a.day in kc_sat else "tablo"])
    print(f"\nGünlük tablo: {args.out}")


if __name__ == "__main__":
    main()
