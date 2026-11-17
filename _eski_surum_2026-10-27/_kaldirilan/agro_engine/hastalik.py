"""Hastalık riski komutu.

Örnek (2026 buğday, uydu serisiyle çiçeklenme dönemi otomatik bulunur):
    py -m agro_engine.hastalik --lat 40.7554 --lon 35.4852 --crop bugday \\
        --start 2026-03-01 --end 2026-07-05 --ndvi-csv bugday_seri.csv

Çıktı: ekranda yüksek riskli dönemler, hastalik.csv (günlük) ve hastalik.png.
Çevrimdışı deneme için --hourly-csv (zaman,sicaklik,nem,yagis) verilebilir.
"""
from __future__ import annotations

import argparse
import csv
from datetime import date, datetime

from .disease import DISEASES, Hour, analyse, flowering_from_ndvi


def load_hourly_csv(path):
    with open(path, encoding="utf-8-sig") as f:
        return [Hour(datetime.fromisoformat(r["zaman"]), float(r["sicaklik"]),
                     float(r["nem"]), float(r["yagis"])) for r in csv.DictReader(f)]


def plot(res, path, title, ndvi_obs=None, flowering=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from datetime import timedelta

    colors = {"yüksek": "#c0392b", "orta": "#f0a500", "düşük": "#e8eef2"}
    names = [r["disease"].name for r in res.values()]
    fig, ax = plt.subplots(figsize=(12, 1.2 + 0.7 * len(res)))
    for row, r in enumerate(res.values()):
        for d, lv in r["levels"].items():
            ax.barh(row, 1, left=d, height=0.7, color=colors[lv], linewidth=0)
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels(names)
    ax.invert_yaxis()
    if flowering:
        ax.axvspan(flowering[0], flowering[1], color="gray", alpha=0.12)
        ax.text(flowering[0], -0.6, " çiçeklenme (tahmini)", fontsize=9, color="dimgray")
    if ndvi_obs:
        ax2 = ax.twinx()
        ax2.plot([d for d, _ in ndvi_obs], [v for _, v in ndvi_obs], "k.-", lw=1, alpha=0.6)
        ax2.set_ylim(0, 1.05)
        ax2.set_ylabel("NDVI")
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=colors["yüksek"], label="yüksek risk"),
                       Patch(color=colors["orta"], label="orta risk")],
              loc="lower right", fontsize=9)
    ax.set_title(title)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def main(argv=None):
    p = argparse.ArgumentParser(description="Hava verisine dayalı hastalık riski")
    p.add_argument("--lat", type=float)
    p.add_argument("--lon", type=float)
    p.add_argument("--crop", default="bugday", choices=["bugday", "arpa"])
    p.add_argument("--start", type=date.fromisoformat, required=True)
    p.add_argument("--end", type=date.fromisoformat, required=True)
    p.add_argument("--ndvi-csv", help="Uydu serisi; çiçeklenme dönemini bulmak ve grafikte göstermek için")
    p.add_argument("--hourly-csv")
    p.add_argument("--out", default="hastalik")
    args = p.parse_args(argv)

    if args.hourly_csv:
        hours = load_hourly_csv(args.hourly_csv)
    else:
        if args.lat is None or args.lon is None:
            p.error("--lat/--lon ya da --hourly-csv gerekli")
        from .openmeteo import fetch_hourly
        hours = fetch_hourly(args.lat, args.lon, args.start, args.end)
    hours = [h for h in hours if args.start <= h.time.date() <= args.end]

    obs, flowering = None, None
    if args.ndvi_csv:
        from .ndvi_kc import load_ndvi_csv
        obs = [(d, v) for d, v in load_ndvi_csv(args.ndvi_csv)
               if args.start <= d <= args.end and 0 <= v <= 1]
        flowering = flowering_from_ndvi(obs)

    res = analyse(hours, args.crop, flowering)
    print(f"{len(hours)} saatlik kayıt, {args.start} → {args.end}")
    if flowering:
        print(f"Tahmini çiçeklenme (NDVI zirvesinden): {flowering[0]:%d.%m} – {flowering[1]:%d.%m}")
    else:
        print("Not: --ndvi-csv verilmedi; başak yanıklığı riski tüm Mayıs–Haziran için hesaplandı.")
    for r in res.values():
        dz = r["disease"]
        n = sum(r["favourable"].values())
        print(f"\n{dz.name}: enfeksiyona uygun {n} gün  ({dz.note})")
        if r["periods"]:
            for a, b in r["periods"]:
                print(f"  YÜKSEK RİSK: {a:%d.%m} – {b:%d.%m}")
        else:
            print("  Yüksek riskli dönem yok.")
    print("\nNot: Kurallar yaklaşıktır; tarlada görülen hastalıkla karşılaştırılarak kalibre edilmeli.")

    with open(args.out + ".csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        keys = list(res)
        w.writerow(["tarih"] + [f"{k}_uygun" for k in keys] + [f"{k}_risk" for k in keys])
        for d in sorted(next(iter(res.values()))["levels"]):
            w.writerow([d] + [int(res[k]["favourable"][d]) for k in keys]
                       + [res[k]["levels"][d] for k in keys])
    plot(res, args.out + ".png", f"Hastalık riski, {args.crop}, {args.start:%Y}", obs, flowering)
    print(f"Kaydedildi: {args.out}.csv, {args.out}.png")


if __name__ == "__main__":
    main()
