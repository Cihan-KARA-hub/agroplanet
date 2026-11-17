"""py -m agro_engine radar: field wetness, rain and irrigation detection with Sentinel-1.

Data: Microsoft Planetary Computer, sentinel-1-rtc (terrain-corrected, free).
Kurulum: py -m pip install planetary-computer pystac-client odc-stac rasterio pyproj shapely matplotlib

Example:
    py -m agro_engine radar --geojson sogan.geojson --start 2026-03-01 --end 2026-10-15 \\
        --out ciktilar/radar/sogan_radar --sulamalar sulamalar_sogan.csv

Limits: at this latitude Sentinel-1 passes over the same orbit every ~6–12 days; several orbits
together every ~2–4 days. Because wetness disappears in 1–3 days on sandy soil, some
irrigations may fall in between and not be seen. Sensitivity drops under dense vegetation.
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta

from .. import config, fileio
from ..errors import AgroError
from ..field.geometry import build_geometry, field_mask
from ..radar import cache, stac
from ..radar.series import add_anomalies, check_known, classify, detect_wet, field_series
from ..reporting import ConsoleReporter


def register(sub):
    p = sub.add_parser("radar", help="Sentinel-1: yağmur ve sulama tespiti",
                       description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--geojson")
    p.add_argument("--lat", type=float)
    p.add_argument("--lon", type=float)
    p.add_argument("--radius", type=float, default=60, help="Nokta modunda yarıçap, m (radar için geniş tut)")
    p.add_argument("--start", required=True)
    p.add_argument("--end", default=date.today().isoformat())
    p.add_argument("--inset", type=float, default=config.FIELD_INSET_M)
    p.add_argument("--esik", type=float, default=config.WET_THRESHOLD_DB, help="Islanma eşiği, dB")
    p.add_argument("--sulamalar", help="Bilinen sulamalar (tarih,mm) — isabet kontrolü için")
    p.add_argument("--yagissiz", action="store_true", help="Yağış verisini çekme")
    p.add_argument("--cevrimdisi", action="store_true")
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--out", default="tarla_radar")
    p.set_defaults(func=run)


def load_rain(lat, lon, start: date, end: date) -> dict[date, float]:
    from ..weather.openmeteo import fetch_history
    return {w.day: w.precip for w in fetch_history(lat, lon, start, end)}


def run(args):
    from ..report.radar import plot_radar
    rep = ConsoleReporter()
    geom = build_geometry(args.lat, args.lon, args.radius, args.geojson)
    if args.cevrimdisi:
        gbox, acqs = cache.load_offline(geom.bbox, geom.epsg, args.start, args.end, reporter=rep)
    else:
        items = stac.search_items(geom.bbox, args.start, args.end)
        print(f"{len(items)} radar sahnesi bulundu")
        if not items:
            raise AgroError("Bu aralıkta radar sahnesi yok.")
        gbox, acqs = cache.load_acquisitions(items, geom.bbox, geom.epsg, workers=args.workers,
                                             reporter=rep)
    mask = field_mask(gbox, geom.utm, args.inset)
    print(f"Tarla içinde {int(mask.sum())} piksel")
    if mask.sum() < 30:
        print("Uyarı: radar gürültülüdür; bu kadar küçük bir tarlada sonuç güvenilmez olabilir.")

    rows = add_anomalies(field_series(acqs, mask))
    if not rows:
        raise AgroError("Kullanılabilir radar geçişi yok.")
    print(f"{len(rows)} geçiş, yörüngeler: {', '.join(sorted({r.orbit for r in rows}))}")

    rain = None
    if not args.yagissiz:
        try:
            lat, lon = geom.centroid
            rain = load_rain(lat, lon, rows[0].day - timedelta(days=5), rows[-1].day)
        except Exception as e:
            print(f"Yağış verisi alınamadı ({type(e).__name__}); sınıflama yapılmadan devam.")

    known = fileio.load_irrigation_dates(args.sulamalar) if args.sulamalar else []
    events = classify(detect_wet(rows, args.esik), rain, irrigation_days=set(known))
    print(f"\nIslanma olayları (VV sapması >= {args.esik} dB):")
    if not events:
        print("  yok")
    for e in events:
        extra = f", önceki 3 günde yağış {e.rain_mm:.0f} mm" if e.rain_mm is not None else ""
        print(f"  {e.obs.day}  {e.obs.orbit}  +{e.obs.vv_anomaly:.1f} dB  → {e.kind}{extra}")

    if known:
        print("\nBilinen sulamalar:")
        for k, status, r in check_known(rows, known, args.esik):
            if r is None:
                print(f"  {k}: sonraki 3 günde radar geçişi yok")
            else:
                print(f"  {k}: {status} ({r.day}, {r.orbit}, sapma {r.vv_anomaly:+.1f} dB)")

    fileio.write_radar_csv(args.out + ".csv", rows, rain)
    plot_radar(rows, events, args.out + ".png", f"Sentinel-1 ıslaklık, {int(mask.sum())} piksel",
               rain, known)
    print(f"\nKaydedildi: {args.out}.csv, {args.out}.png")
