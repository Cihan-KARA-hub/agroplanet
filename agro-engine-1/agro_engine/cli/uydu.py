"""py -m agro_engine uydu <komut>: Sentinel-2 analizleri.

  seri      NDVI (greenness), NDRE (chlorophyll) and NDMI (water content) series over the season.
            Dates with haze, thin cloud and snow (AOT / blue band) are skipped automatically.
            Output: <out>.csv (used with sulama --ndvi-csv) and <out>.png
  hasar     Finds the period where NDVI drops suddenly (or uses the dates given with --olay / --once --sonra),
            and compares before and after pixel by pixel.
  goruntu   NDVI / NDRE / NDMI maps for every cloud-free date, a summary and an animation.
  fenoloji  Green-up and yellowing date for every 10 m pixel; maps which part of the field
            dried out early.

Examples:
    py -m agro_engine uydu seri --geojson bugday.geojson --start 2025-10-15 --end 2026-07-31 --out ciktilar/uydu_seri/bugday_seri
    py -m agro_engine uydu hasar --geojson tarla2.geojson --once 2026-05-27 --sonra 2026-06-06
    py -m agro_engine uydu fenoloji --geojson bugday2.geojson --start 2025-10-15 --end 2026-07-31 --cevrimdisi

Field boundary: draw the field on geojson.io, save it with "Save > GeoJSON" and pass it with --geojson.
If no boundary is given, a circle of radius --radius (default 30 m) around --lat/--lon is used.
Kurulum: py -m pip install pystac-client odc-stac rasterio pyproj shapely matplotlib pillow
"""
from __future__ import annotations

import argparse
import os
from datetime import date, timedelta

import numpy as np

from .. import config, fileio
from ..errors import AgroError
from ..field.geometry import build_geometry, crop_window, field_mask, outline_px
from ..optical import cloudmask
from ..optical.damage import best_scene, damage_stats, scene_on
from ..optical.events import detect_drops, pick_event
from ..optical.indices import scene_indices
from ..optical.phenology import (PHASES, ordinal_to_date, phenology_maps,
                                 summarise as pheno_summary)
from ..optical.scene import load_field_scene
from ..optical.series import hazy_days, time_series
from ..reporting import ConsoleReporter


# ---------------------------------------------------------------- ortak
def _common(sp):
    sp.add_argument("--lat", type=float)
    sp.add_argument("--lon", type=float)
    sp.add_argument("--geojson", help="Tarla sınırı (WGS84 GeoJSON)")
    sp.add_argument("--radius", type=float, default=30, help="Nokta modunda yarıçap, m")
    sp.add_argument("--inset", type=float, default=config.FIELD_INSET_M,
                    help="Sınırdan içeri çekme, m")
    sp.add_argument("--max-cloud", type=float, default=config.MAX_CLOUD,
                    help="Sahne bulut üst sınırı (%%); tarla üstündeki bulut ayrıca piksel bazında ayıklanır")
    sp.add_argument("--workers", type=int, default=8, help="Paralel indirme sayısı")
    sp.add_argument("--min-valid", type=float, default=config.MIN_VALID,
                    help="Bir tarihin sayılması için gereken bulutsuz piksel oranı")
    sp.add_argument("--min-drop", type=float, default=config.MIN_DROP,
                    help="Ani düşüş sayılacak en küçük NDVI farkı")
    sp.add_argument("--cevrimdisi", action="store_true",
                    help="İnternete çıkma; yalnızca önbellekteki görüntüleri kullan")
    sp.add_argument("--pus-kapali", action="store_true",
                    help="Pus filtresini kapat (puslu tarihler de kullanılır)")
    sp.add_argument("--max-aot", type=float, default=config.MAX_AOT,
                    help="Puslu sayılacak tarla medyan AOT eşiği")
    sp.add_argument("--maske", default=None, metavar="METIN",
                    help=f"Bulut maskesi: scl, fmask4, cloudscore; '+' ile birleşir, ':dN' genişletir "
                         f"(örnek: scl+fmask4, scl:d1). Varsayılan: {config.CLOUD_MASK}")
    sp.add_argument("--aykiri-kapali", action="store_true",
                    help="Zaman serisi aykırı değer filtresini kapat (geçici çukurlar kalır)")


def register(sub):
    u = sub.add_parser("uydu", help="Sentinel-2: seri, hasar, goruntu, fenoloji",
                       description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s2 = u.add_subparsers(dest="uydu_komut", required=True)

    s = s2.add_parser("seri", help="NDVI / NDRE / NDMI zaman serisi")
    _common(s)
    s.add_argument("--start", required=True)
    s.add_argument("--end", default=date.today().isoformat())
    s.add_argument("--olay", action="append", help="Grafikte işaretlenecek tarih (birden fazla olabilir)")
    s.add_argument("--out", default="tarla_seri")
    s.set_defaults(func=cmd_seri)

    h = s2.add_parser("hasar", help="Olay öncesi / sonrası NDVI karşılaştırması")
    _common(h)
    h.add_argument("--olay", help="Olay tarihi biliniyorsa, ör. 2026-05-20; "
                                  "verilmezse --start/--end aralığında model kendisi arar")
    h.add_argument("--start")
    h.add_argument("--end")
    h.add_argument("--once", help="Karşılaştırılacak ilk görüntünün tarihi (seri çıktısından)")
    h.add_argument("--sonra", help="Karşılaştırılacak ikinci görüntünün tarihi")
    h.add_argument("--window", type=int, default=20, help="Olayın kaç gün öncesine/sonrasına bakılır")
    h.add_argument("--out", default="hasar_harita")
    h.set_defaults(func=cmd_hasar)

    g = s2.add_parser("goruntu", help="Her tarih için NDVI / NDRE / NDMI haritaları, özet ve animasyon")
    _common(g)
    g.add_argument("--start", required=True)
    g.add_argument("--end", default=date.today().isoformat())
    g.add_argument("--out", default="tarla_goruntuler", help="Çıktı klasörü")
    g.add_argument("--hepsi", action="store_true", help="Bulutlu ve puslu tarihleri de kaydet")
    g.add_argument("--geotiff", action="store_true", help="Her tarih için GeoTIFF de yaz (QGIS vb.)")
    g.add_argument("--sure", type=int, default=700, help="Animasyonda kare süresi, ms")
    g.add_argument("--goreli", action="store_true",
                   help="NDVI ve NDMI renklerini de her tarihin kendi aralığına göre ölçekle "
                        "(NDRE her zaman böyle); tarla içi farkı karşılaştırmak için")
    g.set_defaults(func=cmd_goruntu)

    f = s2.add_parser("fenoloji", help="Piksel bazında yeşerme / sararma tarihi haritası")
    _common(f)
    f.add_argument("--start", required=True, help="Sezon başı (ekimden önce)")
    f.add_argument("--end", required=True, help="Sezon sonu (hasattan sonra)")
    f.add_argument("--esik", type=float, default=5, help="Erken/geç sayılacak gün farkı")
    f.add_argument("--aralik", type=float, default=15, help="Haritada renk aralığı, ± gün")
    f.add_argument("--geotiff", action="store_true")
    f.add_argument("--out", default="tarla_fenoloji")
    f.set_defaults(func=cmd_fenoloji)


def prepare(args, start: str, end: str):
    cloudmask.set_default(args.maske)
    print(f"Bulut maskesi: {cloudmask.default_provider().spec}")
    geom = build_geometry(args.lat, args.lon, args.radius, args.geojson)
    return load_field_scene(geom, start, end, offline=args.cevrimdisi, max_cloud=args.max_cloud,
                            workers=args.workers, inset_m=args.inset, reporter=ConsoleReporter())


def series_for(args, scene):
    return time_series(scene.cube, scene.mask, args.min_valid, haze=not args.pus_kapali,
                       max_aot=args.max_aot, outliers=False if args.aykiri_kapali else None)


def _print_drops(events):
    if not events:
        print("Belirgin ani düşüş bulunamadı.")
        return
    print("Tespit edilen düşüşler:")
    for e in events:
        leke = "; tarla içinde düzensiz (lekeli) — dolu/sel için tipik" if e.patchy else ""
        print(f"  {e.before:%d.%m} → {e.after:%d.%m}  NDVI {e.ndvi_before:.2f} → "
              f"{e.ndvi_after:.2f} (−{e.drop:.2f})  {e.kind.label}{leke}")


def _canvas(scene, margin=3):
    from ..report.optical import FieldCanvas
    geom_utm = scene.geom.utm
    full = field_mask(scene.cube.geobox, geom_utm, 0)
    r0, r1, c0, c1 = crop_window(full, margin)
    outline = outline_px(geom_utm, scene.cube.geobox.affine, r0, c0)
    return FieldCanvas(full[r0:r1, c0:c1], outline), (r0, r1, c0, c1)


def _crop_affine(scene, r0, c0):
    from rasterio.transform import Affine
    return scene.cube.geobox.affine * Affine.translation(c0, r0)


# ---------------------------------------------------------------- seri
def cmd_seri(args):
    from ..report.optical import plot_series
    scene = prepare(args, args.start, args.end)
    obs = series_for(args, scene)
    fileio.write_series_csv(args.out + ".csv", obs)
    ok = [o for o in obs if o.usable]
    print(f"{len(ok)} / {len(obs)} tarih bulutsuz ve kullanılabilir")
    hazy = [o for o in obs if o.hazy]
    if hazy:
        print("Puslu sayılıp atlanan tarihler: "
              + ", ".join(f"{o.day.isoformat()} ({o.note})" for o in hazy))
    for o in ok:
        print(f"  {o.day.isoformat()}  NDVI {o.ndvi:.2f}  NDMI {o.ndmi:.2f}  "
              f"(geçerli %{o.valid_frac * 100:.0f})")
    detected = detect_drops(obs, args.min_drop)
    _print_drops(detected)
    marks = [date.fromisoformat(e) for e in (args.olay or [])]
    plot_series(obs, args.out + ".png", f"Tarla indeksleri, {scene.pixels} piksel", marks, detected)
    print(f"Kaydedildi: {args.out}.csv, {args.out}.png")


# ---------------------------------------------------------------- hasar
def cmd_hasar(args):
    from ..report.optical import plot_damage
    if args.once and args.sonra:
        d0, d1 = date.fromisoformat(args.once), date.fromisoformat(args.sonra)
        scene = prepare(args, (d0 - timedelta(days=1)).isoformat(), (d1 + timedelta(days=1)).isoformat())
        b = scene_on(scene.cube, scene.mask, d0)
        a = scene_on(scene.cube, scene.mask, d1)
        if not b or not a:
            have = ", ".join(str(d) for d in scene.cube.days)
            raise AgroError(f"Bu tarihlerden birinde görüntü yok. Elimdeki günler: {have}")
    elif args.olay:
        ev = date.fromisoformat(args.olay)
        scene = prepare(args, (ev - timedelta(days=args.window)).isoformat(),
                        (ev + timedelta(days=args.window)).isoformat())
        hazy = hazy_days(series_for(args, scene))
        b = best_scene(scene.cube, scene.mask, ev, after=False, window=args.window,
                       min_valid=args.min_valid, exclude=hazy)
        a = best_scene(scene.cube, scene.mask, ev, after=True, window=args.window,
                       min_valid=args.min_valid, exclude=hazy)
        if not b or not a:
            raise AgroError(f"Olayın {args.window} gün öncesinde ve sonrasında bulutsuz görüntü "
                            f"bulunamadı; --window değerini büyütmeyi dene.")
    else:
        if not args.start or not args.end:
            raise AgroError("--olay vermezsen --start ve --end ile aranacak dönemi ver.")
        scene = prepare(args, args.start, args.end)
        detected = detect_drops(series_for(args, scene), args.min_drop)
        _print_drops(detected)
        ev_ = pick_event(detected)
        if not ev_:
            raise AgroError("Haritalanacak bir düşüş yok.")
        print(f"\nHaritalanan: {ev_.before:%d.%m.%Y} → {ev_.after:%d.%m.%Y}")
        b = scene_on(scene.cube, scene.mask, ev_.before)
        a = scene_on(scene.cube, scene.mask, ev_.after)
    ok = scene.mask & b.valid & a.valid
    st = damage_stats(b.ndvi, a.ndvi, ok)
    print(f"Önce:  {b.day}, tarlanın %{b.valid_frac * 100:.0f}'i bulutsuz")
    print(f"Sonra: {a.day}, tarlanın %{a.valid_frac * 100:.0f}'i bulutsuz")
    print(f"NDVI medyan: {st.ndvi_before:.2f} → {st.ndvi_after:.2f} (değişim {st.median_change:+.2f})")
    print(f"NDVI'ı 0.10'dan fazla düşen alan: %{st.frac_drop_010 * 100:.0f}")
    print(f"NDVI'ı 0.20'den fazla düşen alan: %{st.frac_drop_020 * 100:.0f}")
    print("Not: Olgunlaşma döneminde NDVI doğal olarak da düşer; sonucu aynı dönemdeki "
          "komşu, hasar görmemiş bir tarlayla karşılaştırmak en güvenilir yoldur.")
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    plot_damage(b.ndvi, a.ndvi, ok, args.out + ".png", b.day, a.day, st)
    print(f"Kaydedildi: {args.out}.png")


# ---------------------------------------------------------------- goruntu
def cmd_goruntu(args):
    from ..report.optical import make_gif, plot_scene, plot_summary, write_geotiff
    scene = prepare(args, args.start, args.end)
    canvas, (r0, r1, c0, c1) = _canvas(scene)
    folder = args.out
    os.makedirs(folder, exist_ok=True)
    hazy = {o.day: o.note for o in series_for(args, scene) if o.hazy}
    cube, mask, n = scene.cube, scene.mask, scene.pixels

    kept, index = [], []
    for i, d in enumerate(cube.days):
        if d in hazy and not args.hepsi:
            continue
        ix = scene_indices(cube.bands(i), cube.offset(i))
        frac = float((ix.valid & mask).sum()) / n if n else 0.0
        if frac < args.min_valid and not args.hepsi:
            continue
        nv, nm, nr, va = (x[r0:r1, c0:c1] for x in (ix.ndvi, ix.ndmi, ix.ndre, ix.valid))
        png = os.path.join(folder, f"{d.isoformat()}.png")
        med_v, med_m, med_r = plot_scene(canvas, d, nv, nr, nm, va, frac, args.goreli,
                                         hazy.get(d), png)
        if args.geotiff:
            write_geotiff(os.path.join(folder, f"{d.isoformat()}.tif"),
                          [(np.where(va, nv, np.nan), "NDVI"), (np.where(va, nm, np.nan), "NDMI"),
                           (np.where(va, nr, np.nan), "NDRE")],
                          _crop_affine(scene, r0, c0), scene.geom.epsg)
        kept.append((d, nv, va, png, nr))
        index.append({"tarih": d.isoformat(), "bulutsuz_oran": round(frac, 2),
                      "ndvi_medyan": round(med_v, 4), "ndmi_medyan": round(med_m, 4),
                      "ndre_medyan": round(med_r, 4) if med_r is not None else "",
                      "dosya": os.path.basename(png)})
        print(f"\r  Harita: {len(kept)} tarih", end="", flush=True)
    print()
    if not kept:
        raise AgroError("Bulutsuz tarih yok.")
    fileio.write_image_index_csv(os.path.join(folder, "liste.csv"), index)

    inside = canvas.inside
    plot_summary(canvas, [(d, nv, va) for d, nv, va, _, _ in kept],
                 "NDVI, sezon boyunca" + (" (her tarih kendi aralığında)" if args.goreli
                                          else " (kırmızı = çıplak/kuru, yeşil = gür)"),
                 os.path.join(folder, "ozet_ndvi.png"), relative=args.goreli)
    with_re = [(d, nr, va) for d, _, va, _, nr in kept if np.isfinite(nr[inside & va]).any()]
    if with_re:
        plot_summary(canvas, with_re,
                     "NDRE, sezon boyunca (her tarih kendi aralığında: tarla içi farkı gösterir)",
                     os.path.join(folder, "ozet_ndre.png"), relative=True)
    err = make_gif([p for _, _, _, p, _ in kept], os.path.join(folder, "animasyon.gif"), args.sure)
    gif = ", animasyon.gif" if err is None else f" (animasyon yapılamadı: {err})"
    print(f"Kaydedildi: {folder}/ — {len(kept)} tarih haritası, ozet_ndvi.png"
          + (", ozet_ndre.png" if with_re else "") + f", liste.csv{gif}"
          + (", GeoTIFF dosyaları" if args.geotiff else ""))


# ---------------------------------------------------------------- fenoloji
def _fmt(x):
    d = ordinal_to_date(x)
    return d.strftime("%d.%m.%Y") if d else "—"


def cmd_fenoloji(args):
    from ..report.optical import plot_phenology, write_geotiff
    scene = prepare(args, args.start, args.end)
    hazy = hazy_days(series_for(args, scene))
    if hazy:
        print("Puslu tarihler kullanılmadı: " + ", ".join(sorted(d.isoformat() for d in hazy)))
    mask = scene.mask
    ph = phenology_maps(scene.cube, mask, hazy)
    s = pheno_summary(ph, mask, args.esik)
    print(f"\nTarla medyanı ({s.pixels} piksel):")
    for k, name in enumerate(PHASES):
        print(f"  {name:8s} {_fmt(s.medians[k])}   (%{100 * s.found_frac[k]:.0f} pikselde bulundu)")
    if s.early_frac is not None:
        print(f"\nSararma: tarlanın %{s.early_frac * 100:.0f}'i medyandan {args.esik:.0f}+ gün ERKEN, "
              f"%{s.late_frac * 100:.0f}'i {args.esik:.0f}+ gün GEÇ sarardı "
              f"(%10–%90 aralığı {s.sen_p10_days:+.0f} / {s.sen_p90_days:+.0f} gün)")
    if s.green_median_days is not None:
        print(f"Yeşil kalma süresi (yeşermeden sararmaya): medyan {s.green_median_days:.0f} gün, "
              f"%10–%90 {s.green_p10_days:.0f}–{s.green_p90_days:.0f} gün")
    fileio.write_phenology_csv(args.out + ".csv", s, _fmt)

    canvas, (r0, r1, c0, c1) = _canvas(scene)
    green = ph[2] - ph[0]
    med = s.medians
    cut = lambda a: a[r0:r1, c0:c1]
    panels = [(cut(ph[0] - med[0]), f"Yeşerme · medyan {_fmt(med[0])}"),
              (cut(ph[2] - med[2]), f"Sararma · medyan {_fmt(med[2])}"),
              (cut(green - np.nanmedian(green[mask])), "Yeşil kalma süresi")]
    plot_phenology(panels, canvas.outline, cut(mask), args.out + ".png", args.aralik)
    if args.geotiff:
        m = cut(mask)
        write_geotiff(args.out + ".tif",
                      [(np.where(m, cut(ph[k]), np.nan), f"{PHASES[k]} (gün, ordinal)") for k in range(3)],
                      _crop_affine(scene, r0, c0), scene.geom.epsg)
    print(f"Kaydedildi: {args.out}.png, {args.out}.csv" + (f", {args.out}.tif" if args.geotiff else ""))
