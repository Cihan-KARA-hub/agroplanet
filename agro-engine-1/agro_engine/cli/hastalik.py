"""py -m agro_engine hastalik: disease risk from weather data.

Example (2026 wheat, the flowering period is found automatically from the satellite series):
    py -m agro_engine hastalik --lat 40.7554 --lon 35.4852 --crop bugday \\
        --start 2026-03-01 --end 2026-07-05 --ndvi-csv ciktilar/uydu_seri/bugday_seri.csv

Output: high-risk periods on screen, <out>.csv (daily) and <out>.png.
For an offline trial, --hourly-csv (zaman,sicaklik,nem,yagis) can be given.
"""
from __future__ import annotations

import argparse
from datetime import date

from .. import fileio
from ..disease.rules import analyse, flowering_from_ndvi


def register(sub):
    p = sub.add_parser("hastalik", help="Hava verisinden hastalık riski (buğday, arpa)",
                       description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--lat", type=float)
    p.add_argument("--lon", type=float)
    p.add_argument("--crop", default="bugday", choices=["bugday", "arpa"])
    p.add_argument("--start", type=date.fromisoformat, required=True)
    p.add_argument("--end", type=date.fromisoformat, required=True)
    p.add_argument("--ndvi-csv", help="Uydu serisi; çiçeklenme dönemini bulmak ve grafikte göstermek için")
    p.add_argument("--hourly-csv")
    p.add_argument("--out", default="hastalik")
    p.set_defaults(func=run, _parser=p)


def run(args):
    if args.hourly_csv:
        hours = fileio.load_hourly_csv(args.hourly_csv)
    else:
        if args.lat is None or args.lon is None:
            args._parser.error("--lat/--lon ya da --hourly-csv gerekli")
        from ..weather.openmeteo import fetch_hourly
        hours = fetch_hourly(args.lat, args.lon, args.start, args.end)
    hours = [h for h in hours if args.start <= h.time.date() <= args.end]

    obs, flowering = None, None
    if args.ndvi_csv:
        obs = [(d, v) for d, v in fileio.load_ndvi_csv(args.ndvi_csv)
               if args.start <= d <= args.end and 0 <= v <= 1]
        flowering = flowering_from_ndvi(obs)

    res = analyse(hours, args.crop, flowering)
    print(f"{len(hours)} saatlik kayıt, {args.start} → {args.end}")
    if flowering:
        print(f"Tahmini çiçeklenme (NDVI zirvesinden): {flowering[0]:%d.%m} – {flowering[1]:%d.%m}")
    else:
        print("Not: --ndvi-csv verilmedi; başak yanıklığı riski tüm Mayıs–Haziran için hesaplandı.")
    for r in res.values():
        n = sum(r.favourable.values())
        print(f"\n{r.disease.name}: enfeksiyona uygun {n} gün  ({r.disease.note})")
        if r.periods:
            for a, b in r.periods:
                print(f"  YÜKSEK RİSK: {a:%d.%m} – {b:%d.%m}")
        else:
            print("  Yüksek riskli dönem yok.")
    print("\nNot: Kurallar yaklaşıktır; tarlada görülen hastalıkla karşılaştırılarak kalibre edilmeli.")

    from ..report.disease import plot_disease
    fileio.write_disease_csv(args.out + ".csv", res)
    plot_disease(res, args.out + ".png", f"Hastalık riski, {args.crop}, {args.start:%Y}", obs, flowering)
    print(f"Kaydedildi: {args.out}.csv, {args.out}.png")
