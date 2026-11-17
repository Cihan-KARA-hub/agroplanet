"""py -m agro_engine sulama: replays a past season.

Example (2026 sunflower):
    py -m agro_engine sulama --lat 40.761196 --lon 35.478364 --crop aycicegi \\
        --planting 2026-04-04 --end 2026-08-15 --soil kumlu_tin --method salma \\
        --irrigations sulamalar.csv --normal-yield 400

For winter wheat / barley the planting date is in autumn, e.g. --planting 2025-10-25.
sulamalar.csv:  tarih,mm   (e.g. 2026-06-12,40) — gross water applied to the field.
To run offline, --weather-csv (tarih,et0,yagis) can be given.
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta

from .. import fileio
from ..analysis.backtest import SimResult, simulate, summarise
from ..config import EFFICIENCY, HORIZON_DAYS, WETTED_FRACTION
from ..core.crops import CROPS, Crop
from ..core.soils import SOILS
from ..core.water_balance import DayInput, Field, climate_adjusted


def parse_stages(text: str) -> tuple[int, int, int, int]:
    parts = [int(x) for x in text.split(",")]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("--stages dört sayı olmalı: baslangic,gelisme,orta,son")
    return tuple(parts)  # type: ignore[return-value]


def register(sub):
    p = sub.add_parser("sulama", help="Geçmiş sezonu su dengesiyle oynat (gerçek vs model)",
                       description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--lat", type=float)
    p.add_argument("--lon", type=float)
    p.add_argument("--crop", default="aycicegi", choices=CROPS)
    p.add_argument("--planting", type=date.fromisoformat, required=True)
    p.add_argument("--end", type=date.fromisoformat)
    p.add_argument("--stages", type=parse_stages,
                   help="Dönem uzunlukları (gün): baslangic,gelisme,orta,son — ör. 25,35,45,25. "
                        "Verilmezse tablo değerleri --end'e göre ölçeklenir.")
    p.add_argument("--soil", default="tin", choices=SOILS)
    p.add_argument("--method", default="damla", choices=EFFICIENCY)
    p.add_argument("--irrigations", help="Gerçek sulamalar: tarih,mm (brüt)")
    p.add_argument("--weather-csv", help="Çevrimdışı hava: tarih,et0,yagis")
    p.add_argument("--forecast", default="mukemmel", choices=["mukemmel", "yok"])
    p.add_argument("--normal-yield", type=float, help="Normal yıl verimi, kg/da")
    p.add_argument("--ndvi-csv", help="uydu seri çıktısı; Kc uydudan hesaplanır")
    p.add_argument("--initial-depletion", type=float, default=0.0,
                   help="Ekimde TAW'ın tükenmiş oranı (0 = toprak tarla kapasitesinde)")
    p.add_argument("--out", default="backtest.csv")
    p.set_defaults(func=run, _parser=p)


def load_weather(args):
    if args.weather_csv:
        return fileio.load_weather_csv(args.weather_csv)
    from ..weather.openmeteo import fetch_history
    # pull a few extra days so that the forecast window can also see the end of the season
    end = args.end + timedelta(days=HORIZON_DAYS)
    return [(w.day, w.et0, w.precip, w.u2, w.rh_min)
            for w in fetch_history(args.lat, args.lon, args.planting, end)]


def print_summary(name: str, res: SimResult, method: str, crop: Crop, normal_yield):
    s = summarise(res, crop)
    print(f"\n== {name} ==")
    print(f"  Bitki su tüketimi (ETc):  {s.eta_mm:6.0f} mm  (ihtiyacın %{100 * s.eta_mm / s.etm_mm:.0f}'i)")
    print(f"  Etkili yağış:             {s.effective_rain_mm:6.0f} mm")
    print(f"  Sulama (net / brüt):      {s.irrigation_net_mm:6.0f} / "
          f"{s.irrigation_net_mm / EFFICIENCY[method]:.0f} mm, {s.irrigation_count} kez")
    print(f"  Derine kaçan su:          {s.deep_percolation_mm:6.0f} mm")
    print(f"  Stresli gün:              {s.stressed_days:6d}  (kaçırılan ET {s.missed_et_mm:.0f} mm)")
    if normal_yield:
        print(f"  Tahmini verim:            {s.yield_ratio * normal_yield:6.0f} kg/da  "
              f"(normalin %{s.yield_ratio * 100:.0f}'i)")
    else:
        print(f"  Tahmini verim:            normalin %{s.yield_ratio * 100:.0f}'i")
    for st in res.history:
        if st.irrigation > 0:
            print(f"    {st.day}  net {st.irrigation:5.1f} mm  (brüt {st.irrigation / EFFICIENCY[method]:5.1f})")
    for d, rain in res.postponed:
        print(f"    {d}  ertelendi: sonraki {HORIZON_DAYS} günde ~{rain:.0f} mm yağış")
    if res.cutoff_day:
        print(f"    {res.cutoff_day}  sulama kesildi (olgunlaşma)")


def run(args):
    crop = CROPS[args.crop]
    if args.stages:
        crop = crop.with_stages(*args.stages)
    elif args.end is not None:
        crop = crop.fitted_to((args.end - args.planting).days + 1)  # same rule as the worker
    if args.end is None:
        args.end = args.planting + timedelta(days=crop.season_length - 1)
    if not args.weather_csv and (args.lat is None or args.lon is None):
        args._parser.error("--lat/--lon ya da --weather-csv gerekli")

    weather = [w for w in load_weather(args) if w[0] >= args.planting]
    crop = climate_adjusted(crop, args.planting,
                            [DayInput(w[0], w[1], w[2], u2=w[3] if len(w) > 3 else None,
                                      rh_min=w[4] if len(w) > 4 else None) for w in weather])
    field = Field(crop, SOILS[args.soil], args.planting, irrigation_fw=WETTED_FRACTION[args.method],
                  initial_depletion_frac=args.initial_depletion)
    kc_sat = None
    if args.ndvi_csv:
        from ..analysis.ndvi_kc import kcb_series
        obs = fileio.load_ndvi_csv(args.ndvi_csv)
        kc_sat = kcb_series(obs, crop, args.planting, args.end)
        print(f"Uydu: {len(obs)} NDVI gözlemi, sezonun {len(kc_sat)} gününde Kcb uydudan "
              f"(kalan günler tablo değeri)")
    irr = fileio.load_irrigations(args.irrigations, args.method)
    actual = simulate(field, weather, irr, auto=False, end=args.end, kc_overrides=kc_sat)
    model = simulate(field, weather, None, auto=True, forecast=args.forecast, end=args.end,
                     kc_overrides=kc_sat)

    print(f"{crop.name}: sezon {crop.season_length} gün, sulama kesme ekimden "
          f"{crop.irrigation_cutoff_dap}. gün; tahmin: {args.forecast}")
    if crop.note:
        print(f"Not: {crop.note}")
    print_summary("Gerçek sulamalarla", actual, args.method, crop, args.normal_yield)
    print_summary("Modelin önerdiği takvim", model, args.method, crop, args.normal_yield)
    if kc_sat:
        table = simulate(field, weather, irr, auto=False, end=args.end)
        t_etc = sum(s.etc for s in table.history)
        s_etc = sum(s.etc for s in actual.history)
        print(f"\nKarşılaştırma: tablo Kcb ile su ihtiyacı {t_etc:.0f} mm, uydu Kcb ile "
              f"{s_etc:.0f} mm ({(s_etc - t_etc) / t_etc * 100:+.0f}%).")
        print("  Uydu, tarlanın tablodaki ideal tarladan ne kadar seyrek / gür olduğunu yansıtır.")
    fileio.write_backtest_csv(args.out, actual, model, kc_sat)
    print(f"\nGünlük tablo: {args.out}")
