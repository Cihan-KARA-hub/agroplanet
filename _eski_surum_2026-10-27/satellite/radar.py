"""
Sentinel-1 radar ile tarla ıslaklığı: yağmur ve sulama tespiti (deneme sürümü)

Radar (C bandı) toprağın üst birkaç cm'sindeki ıslaklığa duyarlıdır: toprak ıslanınca
geri saçılım (VV) yükselir. Bu betik tarlanın her radar geçişindeki ortalama VV ve VH
değerini çıkarır, aynı yörüngenin mevsimsel seviyesine göre "ani ıslanma" anlarını bulur
ve bunları yağmur verisiyle karşılaştırıp "yağmur" ya da "sulama adayı" olarak ayırır.

Veri: Microsoft Planetary Computer, sentinel-1-rtc (arazi düzeltmeli, ücretsiz).

Kurulum:
    py -m pip install planetary-computer pystac-client odc-stac rasterio pyproj shapely matplotlib

Örnek:
    py satellite/radar.py --geojson aycicegi.geojson --start 2026-03-01 --end 2026-09-30 --out aycicegi_radar
    py satellite/radar.py --geojson sogan.geojson --start 2026-03-01 --end 2026-10-15 --out sogan_radar \\
        --sulamalar sulamalar_sogan.csv          (bilinen sulamalar varsa: isabet kontrolü)

Sınırlar: Sentinel-1 bu enlemde aynı yörüngeden ~6–12 günde bir geçer; birkaç yörünge
birlikte ~2–4 günde bir. Kumlu toprakta ıslaklık 1–3 günde kaybolduğu için bazı
sulamalar arada kalıp görünmeyebilir. Gür bitki örtüsünün altında hassasiyet düşer.
"""
from __future__ import annotations

import argparse
import csv
import glob
import math
import os
import warnings
from datetime import date, datetime, timedelta

import numpy as np

warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=PendingDeprecationWarning)

import tarla_uydu as tu  # noqa: E402  (aynı klasör)

PC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
COLLECTION = "sentinel-1-rtc"
CACHE_DIR = ".radar_onbellek"


# ----------------------------------------------------------------- veri
def search_items(bbox, start: str, end: str):
    import planetary_computer
    import pystac_client
    cat = pystac_client.Client.open(PC_URL, modifier=planetary_computer.sign_inplace)
    return list(cat.search(collections=[COLLECTION], bbox=bbox,
                           datetime=f"{start}/{end}").items())


def orbit_key(item) -> str:
    p = item.properties
    state = (p.get("sat:orbit_state") or "?")[:3]
    return f"{state}{p.get('sat:relative_orbit', '?')}"


def acq_key(item) -> str:
    # aynı gün aynı yörüngeden gelen komşu çerçeveler tek geçiş sayılır
    return f"{item.datetime:%Y-%m-%d}_{orbit_key(item)}"


def load_acquisitions(items, bbox, epsg, cache_dir=CACHE_DIR, workers=8):
    """Her geçiş (tarih + yörünge) için VV ve VH dizileri; önbellekli, grup grup indirir."""
    import hashlib
    gbox = tu.make_geobox(bbox, epsg)
    key = hashlib.sha1(f"{epsg}|{tuple(gbox.affine)[:6]}|{tuple(gbox.shape)}".encode()).hexdigest()[:12]
    folder = os.path.join(cache_dir, key)
    os.makedirs(folder, exist_ok=True)

    groups: dict[str, list] = {}
    for it in items:
        groups.setdefault(acq_key(it), []).append(it)
    path = lambda k: os.path.join(folder, f"{k}.npz")
    missing = [k for k in groups if not os.path.exists(path(k))]
    print(f"{len(groups)} radar geçişi: {len(groups) - len(missing)} önbellekte, {len(missing)} indirilecek")

    if missing:
        from odc.stac import configure_rio, load
        configure_rio(cloud_defaults=True, GDAL_HTTP_MAX_RETRY=5, GDAL_HTTP_RETRY_DELAY=2)
        failed = 0
        for n, k in enumerate(sorted(missing), 1):
            ok = False
            for attempt in range(3):
                try:
                    ds = load(groups[k], bands=["vv", "vh"], geobox=gbox, groupby="solar_day",
                              resampling="bilinear", pool=workers)
                    sl = ds.isel(time=0)
                    np.savez_compressed(path(k), vv=sl["vv"].values.astype("float32"),
                                        vh=sl["vh"].values.astype("float32"))
                    ok = True
                    break
                except Exception:
                    import time
                    time.sleep(3 * (attempt + 1))
            failed += not ok
            print(f"\r  İndiriliyor: {n}/{len(missing)} geçiş", end="", flush=True)
        print()
        if failed:
            print(f"  {failed} geçiş indirilemedi; komutu tekrar çalıştırınca yalnızca onlar indirilir.")

    out = []
    for k in sorted(groups):
        if os.path.exists(path(k)):
            with np.load(path(k)) as z:
                out.append((k, z["vv"], z["vh"]))
    return gbox, out


def load_offline(bbox, epsg, start, end, cache_dir=CACHE_DIR):
    import hashlib
    gbox = tu.make_geobox(bbox, epsg)
    key = hashlib.sha1(f"{epsg}|{tuple(gbox.affine)[:6]}|{tuple(gbox.shape)}".encode()).hexdigest()[:12]
    out = []
    for f in sorted(glob.glob(os.path.join(cache_dir, key, "*.npz"))):
        k = os.path.basename(f)[:-4]
        if start <= k[:10] <= end:
            with np.load(f) as z:
                out.append((k, z["vv"], z["vh"]))
    print(f"Çevrimdışı: önbellekte {len(out)} radar geçişi")
    return gbox, out


# ----------------------------------------------------------------- analiz
def to_db(x):
    return 10 * math.log10(x) if x and x > 0 else float("nan")


def field_series(acqs, mask, min_valid=0.8):
    """Tarla ortalaması doğrusal güçte alınır, sonra dB'ye çevrilir (benek gürültüsü için doğru yol)."""
    n = int(mask.sum())
    rows = []
    for k, vv, vh in acqs:
        ok = mask & np.isfinite(vv) & (vv > 0) & np.isfinite(vh) & (vh > 0)
        if n == 0 or ok.sum() < min_valid * n:
            continue
        mvv, mvh = float(vv[ok].mean()), float(vh[ok].mean())
        t = datetime.strptime(k[:10], "%Y-%m-%d")
        rows.append({"zaman": t, "tarih": t.date(), "yorunge": k.split("_")[1],
                     "vv_db": to_db(mvv), "vh_db": to_db(mvh),
                     "vh_vv_db": to_db(mvh) - to_db(mvv), "piksel": int(ok.sum())})
    rows.sort(key=lambda r: r["zaman"])
    return rows


def add_anomalies(rows, window_days=30):
    """Her geçişin VV'si, AYNI yörüngenin ±window_days içindeki diğer geçişlerinin
    medyanıyla karşılaştırılır (geçişin kendisi hariç). Yörüngeler arası açı farkı
    böylece elenir; geriye mevsimsel seviyeden sapma kalır."""
    for r in rows:
        same = [s["vv_db"] for s in rows if s["yorunge"] == r["yorunge"] and s is not r
                and abs((s["tarih"] - r["tarih"]).days) <= window_days]
        r["vv_anomali"] = r["vv_db"] - float(np.median(same)) if len(same) >= 2 else float("nan")
    return rows


def detect_wet(rows, threshold_db=1.5):
    return [r for r in rows if np.isfinite(r["vv_anomali"]) and r["vv_anomali"] >= threshold_db]


def classify(events, rain_by_day: dict[date, float] | None, rain_mm=5.0, lookback=3):
    """Islanma öncesindeki `lookback` günde (geçiş günü dahil) yağış >= rain_mm ise 'yağmur',
    değilse 'sulama adayı'. Yağış verisi yoksa 'ıslanma'."""
    out = []
    for e in events:
        if rain_by_day is None:
            out.append((e, "ıslanma", None))
            continue
        rain = sum(rain_by_day.get(e["tarih"] - timedelta(days=i), 0.0) for i in range(lookback + 1))
        out.append((e, "yağmur" if rain >= rain_mm else "sulama adayı", rain))
    return out


def check_known(rows, known: list[date], threshold_db=1.5, max_lag=3):
    """Bilinen her sulama için: sonraki max_lag gün içinde radar geçişi var mı, ıslanma görüldü mü?"""
    res = []
    for k in known:
        nxt = [r for r in rows if 0 <= (r["tarih"] - k).days <= max_lag]
        if not nxt:
            res.append((k, "geçiş yok", None))
            continue
        r = max(nxt, key=lambda x: x["vv_anomali"] if np.isfinite(x["vv_anomali"]) else -99)
        hit = np.isfinite(r["vv_anomali"]) and r["vv_anomali"] >= threshold_db
        res.append((k, "görüldü" if hit else "görülmedi", r))
    return res


def load_rain(lat, lon, start: date, end: date) -> dict[date, float]:
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    from agro_engine.openmeteo import fetch_history
    return {w.day: w.precip for w in fetch_history(lat, lon, start, end)}


# ----------------------------------------------------------------- çizim
def plot(rows, classified, path, title, rain=None, known=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 7), sharex=True,
                                   gridspec_kw={"height_ratios": [3, 2]})
    orbits = sorted({r["yorunge"] for r in rows})
    for o in orbits:
        rr = [r for r in rows if r["yorunge"] == o]
        ax1.plot([r["tarih"] for r in rr], [r["vv_anomali"] for r in rr], "o-", ms=4, lw=1,
                 label=f"yörünge {o}")
    ax1.axhline(0, color="gray", lw=0.6)
    for e, kind, _ in classified:
        c = "tab:blue" if kind == "yağmur" else "tab:red" if kind == "sulama adayı" else "tab:purple"
        ax1.plot(e["tarih"], e["vv_anomali"], "*", ms=14, color=c)
    for k in known or []:
        ax1.axvline(k, color="tab:red", ls="--", lw=1)
    ax1.set_ylabel("VV sapması (dB)\nyüksek = daha ıslak")
    ax1.set_title(title + "\n★ mavi = yağmur, ★ kırmızı = sulama adayı, kesikli = bilinen sulama")
    ax1.legend(fontsize=8, loc="upper left")
    ax1.grid(alpha=0.3)
    if rain:
        days = sorted(rain)
        ax2.bar(days, [rain[d] for d in days], color="tab:blue", width=1)
        ax2.set_ylabel("Yağış (mm/gün)")
    ax2b = ax2.twinx()
    ax2b.plot([r["tarih"] for r in rows], [r["vh_vv_db"] for r in rows], "g.", ms=4)
    ax2b.set_ylabel("VH/VV (dB)\nyüksek = daha çok bitki", color="green")
    ax2.grid(alpha=0.3)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


# ----------------------------------------------------------------- komut
def main(argv=None):
    p = argparse.ArgumentParser(description="Sentinel-1 ile yağmur ve sulama tespiti")
    p.add_argument("--geojson")
    p.add_argument("--lat", type=float)
    p.add_argument("--lon", type=float)
    p.add_argument("--radius", type=float, default=60, help="Nokta modunda yarıçap, m (radar için geniş tut)")
    p.add_argument("--start", required=True)
    p.add_argument("--end", default=date.today().isoformat())
    p.add_argument("--inset", type=float, default=10)
    p.add_argument("--esik", type=float, default=1.5, help="Islanma eşiği, dB")
    p.add_argument("--sulamalar", help="Bilinen sulamalar (tarih,mm) — isabet kontrolü için")
    p.add_argument("--yagissiz", action="store_true", help="Yağış verisini çekme")
    p.add_argument("--cevrimdisi", action="store_true")
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--out", default="tarla_radar")
    args = p.parse_args(argv)
    if not args.geojson and (args.lat is None or args.lon is None):
        p.error("--geojson ya da --lat/--lon gerekli")

    geom, epsg = tu.build_geometry(args.lat, args.lon, args.radius, args.geojson)
    b = geom.bounds
    bbox = [b[0] - 5e-4, b[1] - 5e-4, b[2] + 5e-4, b[3] + 5e-4]
    if args.cevrimdisi:
        gbox, acqs = load_offline(bbox, epsg, args.start, args.end)
    else:
        items = search_items(bbox, args.start, args.end)
        print(f"{len(items)} radar sahnesi bulundu")
        if not items:
            raise SystemExit("Bu aralıkta radar sahnesi yok.")
        gbox, acqs = load_acquisitions(items, bbox, epsg, workers=args.workers)
    mask = tu.field_mask(gbox, tu.to_utm(geom, epsg), args.inset)
    print(f"Tarla içinde {int(mask.sum())} piksel")
    if mask.sum() < 30:
        print("Uyarı: radar gürültülüdür; bu kadar küçük bir tarlada sonuç güvenilmez olabilir.")

    rows = add_anomalies(field_series(acqs, mask))
    if not rows:
        raise SystemExit("Kullanılabilir radar geçişi yok.")
    orbits = sorted({r["yorunge"] for r in rows})
    print(f"{len(rows)} geçiş, yörüngeler: {', '.join(orbits)}")

    rain = None
    if not args.yagissiz:
        try:
            c = geom.centroid
            rain = load_rain(c.y, c.x, rows[0]["tarih"] - timedelta(days=5), rows[-1]["tarih"])
        except Exception as e:
            print(f"Yağış verisi alınamadı ({type(e).__name__}); sınıflama yapılmadan devam.")

    events = classify(detect_wet(rows, args.esik), rain)
    print(f"\nIslanma olayları (VV sapması >= {args.esik} dB):")
    if not events:
        print("  yok")
    for e, kind, r in events:
        extra = f", önceki 3 günde yağış {r:.0f} mm" if r is not None else ""
        print(f"  {e['tarih']}  {e['yorunge']}  +{e['vv_anomali']:.1f} dB  → {kind}{extra}")

    known = []
    if args.sulamalar:
        with open(args.sulamalar, encoding="utf-8-sig") as f:
            known = sorted(date.fromisoformat(r["tarih"].strip()) for r in csv.DictReader(f))
        print("\nBilinen sulamalar:")
        for k, status, r in check_known(rows, known, args.esik):
            if r is None:
                print(f"  {k}: sonraki 3 günde radar geçişi yok")
            else:
                print(f"  {k}: {status} ({r['tarih']}, {r['yorunge']}, sapma {r['vv_anomali']:+.1f} dB)")

    with open(args.out + ".csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["zaman", "yorunge", "vv_db", "vh_db", "vh_vv_db", "vv_anomali", "piksel", "yagis_mm"])
        for r in rows:
            w.writerow([r["zaman"].isoformat(), r["yorunge"], f"{r['vv_db']:.2f}", f"{r['vh_db']:.2f}",
                        f"{r['vh_vv_db']:.2f}", f"{r['vv_anomali']:.2f}", r["piksel"],
                        f"{rain.get(r['tarih'], 0):.1f}" if rain else ""])
    plot(rows, events, args.out + ".png", f"Sentinel-1 ıslaklık, {int(mask.sum())} piksel", rain, known)
    print(f"\nKaydedildi: {args.out}.csv, {args.out}.png")


if __name__ == "__main__":
    main()
