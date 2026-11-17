"""
Tarla uydu analizi — Sentinel-2 L2A (Element84 Earth Search, ücretsiz, hesap gerekmez)

İki komut:

  seri   Sezon boyunca tarlanın NDVI (yeşillik), NDRE (klorofil) ve NDMI (su içeriği) serisi.
         Pus ve ince bulut (AOT / mavi bant) olan tarihler otomatik atlanır.

  fenoloji  Her 10 m piksel için yeşerme ve sararma tarihi; tarlanın hangi kısmının erken
         kuruduğunu haritalar.
         Çıktı: tarla_seri.csv (agro_engine.backtest --ndvi-csv ile kullanılır) ve tarla_seri.png

  hasar  NDVI'ın ani düştüğü dönemi kendisi bulur (ya da --olay ile verilen tarihi kullanır),
         öncesi ve sonrası bulutsuz görüntüyü karşılaştırıp düşüşü piksel piksel haritalar.
         Çıktı: hasar_harita.png ve ekranda etkilenen alan oranı

Kurulum:
    pip install pystac-client odc-stac rasterio pyproj shapely pandas matplotlib

Örnekler:
    py satellite/tarla_uydu.py seri --lat 40.761196 --lon 35.478364 --start 2026-03-01 --end 2026-08-31
    py satellite/tarla_uydu.py seri --geojson bugday.geojson --start 2025-10-15 --end 2026-07-15 --olay 2026-05-20
    py satellite/tarla_uydu.py hasar --geojson bugday.geojson --start 2026-03-01 --end 2026-07-15
    py satellite/tarla_uydu.py hasar --geojson bugday.geojson --olay 2026-05-20   (tarih biliniyorsa)

Tarla sınırı: geojson.io'da tarlayı çizip "Save > GeoJSON" ile kaydet ve --geojson ile ver.
Sınır verilmezse nokta etrafında --radius (varsayılan 30 m) yarıçaplı daire kullanılır.
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import date, datetime, timedelta

import warnings

import numpy as np

# Kütüphanelerin kullanıcıyı ilgilendirmeyen sürüm uyarılarını gizle
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=PendingDeprecationWarning)

STAC_URL = "https://earth-search.aws.element84.com/v1"
COLLECTION = "sentinel-2-l2a"
VALID_SCL = (4, 5)  # 4 = bitki örtüsü, 5 = çıplak toprak; bulut/gölge/kar/su atılır
BANDS = ["blue", "red", "nir", "swir16", "rededge1", "aot", "scl"]
# blue + aot (aerosol optik kalınlığı, 20 m): SCL'nin kaçırdığı pus ve ince bulutu yakalamak için.
MAX_AOT = 0.30          # tarla medyan AOT bunun üstündeyse tarih "puslu" sayılır
MAX_BLUE_RISE = 0.025   # ya da mavi yansıma çevredeki açık günlerden bu kadar yüksekse
MAX_BLUE = 0.18         # mavi bu kadar parlaksa kar ya da kalın pus (çıplak toprak ~0.05–0.12)
# rededge1 = B05 (705 nm, 20 m): klorofile duyarlı "kırmızı kenar"; NDRE için.
# Eski önbellek dosyalarında yoktur; çevrimiçi çalıştırmada o günler yeniden indirilir.


# ----------------------------------------------------------------- geometri
def utm_epsg(lon: float, lat: float) -> int:
    zone = int(math.floor((lon + 180) / 6) + 1)
    return (32600 if lat >= 0 else 32700) + zone


def _round_line(coords, nd=5):
    # 5 ondalık ≈ 1 m: elle çizilen parçaların uçları birbirine otursun
    return [(round(x, nd), round(y, nd)) for x, y in coords]


def load_geojson(path: str):
    """Tarla sınırını okur. Çokgen doğrudan kullanılır. geojson.io'da çizgi aracıyla
    çizilmişse (tek ya da birden fazla parça) parçalar birleştirilip çokgene çevrilir."""
    from shapely.geometry import LineString, Polygon, shape
    from shapely.ops import polygonize, unary_union

    with open(path, encoding="utf-8-sig") as f:
        gj = json.load(f)
    if gj.get("type") == "FeatureCollection":
        geoms = [shape(ft["geometry"]) for ft in gj["features"] if ft.get("geometry")]
    elif gj.get("type") == "Feature":
        geoms = [shape(gj["geometry"])]
    else:
        geoms = [shape(gj)]

    polys = [g for g in geoms if g.geom_type in ("Polygon", "MultiPolygon")]
    lines = [g for g in geoms if g.geom_type == "LineString"]
    if polys:
        geom = max(polys, key=lambda g: g.area)
    elif len(lines) == 1 and len(lines[0].coords) >= 3:
        geom = Polygon(list(lines[0].coords))
    elif lines:
        merged = unary_union([LineString(_round_line(l.coords)) for l in lines])
        found = list(polygonize(merged))
        if not found:
            # parçalar kapalı bir halka oluşturmuyor: sırayla uç uca ekleyip kapat
            coords = []
            for l in lines:
                coords.extend(_round_line(l.coords))
            found = [Polygon(coords)]
        geom = max(found, key=lambda g: g.area)
    else:
        geom = geoms[0] if geoms else None
    if geom is None:
        raise SystemExit("GeoJSON dosyasında geometri yok.")
    if geom.geom_type not in ("Polygon", "MultiPolygon"):
        raise SystemExit(f"Tarla sınırı çokgen olmalı (gelen: {geom.geom_type}). "
                         f"geojson.io'da 'Draw a polygon' aracını kullan.")
    if not geom.is_valid:
        geom = geom.buffer(0)
    return geom


def build_geometry(lat=None, lon=None, radius=30.0, geojson=None):
    """WGS84 tarla geometrisi ve UTM EPSG kodu."""
    from pyproj import Transformer
    from shapely.geometry import Point
    from shapely.ops import transform as shp_transform

    if geojson:
        geom = load_geojson(geojson)
        c = geom.centroid
        return geom, utm_epsg(c.x, c.y)
    epsg = utm_epsg(lon, lat)
    to_utm = Transformer.from_crs(4326, epsg, always_xy=True).transform
    to_wgs = Transformer.from_crs(epsg, 4326, always_xy=True).transform
    circle = shp_transform(to_utm, Point(lon, lat)).buffer(radius)
    return shp_transform(to_wgs, circle), epsg


def to_utm(geom_wgs, epsg):
    from pyproj import Transformer
    from shapely.ops import transform as shp_transform
    return shp_transform(Transformer.from_crs(4326, epsg, always_xy=True).transform, geom_wgs)


def field_mask(geobox, geom_utm, inset_m: float = 10.0) -> np.ndarray:
    """True = tarla içi piksel. Kenar pikselleri (yol, komşu tarla) karışmasın diye
    sınır `inset_m` metre içeri çekilir; tarla çok küçükse içeri çekme yapılmaz."""
    from rasterio.features import geometry_mask
    from shapely.geometry import mapping

    def rasterize(g):
        return ~geometry_mask([mapping(g)], out_shape=tuple(geobox.shape),
                              transform=geobox.affine, all_touched=False)

    if inset_m > 0:
        inner = geom_utm.buffer(-inset_m)
        if not inner.is_empty:
            m = rasterize(inner)
            if m.sum() >= 4:
                return m
    return rasterize(geom_utm)


# ----------------------------------------------------------------- veri
def boa_offset_dn(props: dict) -> float:
    """Yansıma = (DN + offset) / 10000. 2022'den sonraki işleme sürümünde (>= 04.00)
    ESA değerlere +1000 ekledi; Earth Search bunu kendisi düzelttiyse özellikte belirtir."""
    if props.get("earthsearch:boa_offset_applied") is True:
        return 0.0
    pb = props.get("s2:processing_baseline")
    try:
        if pb is not None and float(pb) >= 4.0:
            return -1000.0
    except (TypeError, ValueError):
        pass
    return 0.0


def search_items(bbox, start: str, end: str, max_cloud: float):
    import pystac_client
    catalog = pystac_client.Client.open(STAC_URL)
    return list(catalog.search(collections=[COLLECTION], bbox=bbox,
                               datetime=f"{start}/{end}",
                               query={"eo:cloud_cover": {"lt": max_cloud}}).items())


def offsets_by_day(items) -> dict[date, float]:
    out: dict[date, float] = {}
    for it in items:
        out.setdefault(it.datetime.date(), boa_offset_dn(it.properties))
    return out


CACHE_DIR = ".uydu_onbellek"


class Cube:
    """İndirilmiş sahneler: gün başına bant dizileri. xarray yerine basit bir yapı;
    önbellekten okunup yazılabilsin diye."""

    def __init__(self, geobox, days, arrays, offsets):
        from types import SimpleNamespace
        self.days = days
        self._arrays = arrays
        self.offsets = offsets
        self.time = SimpleNamespace(values=np.array(days, dtype="datetime64[D]"))
        self.odc = SimpleNamespace(geobox=geobox)

    def isel(self, time: int):
        return self._arrays[self.days[time]]


def make_geobox(bbox, epsg):
    """Her çalıştırmada birebir aynı ızgara: önbellekteki pikseller üst üste otursun."""
    from odc.geo.geobox import GeoBox
    from pyproj import Transformer
    tr = Transformer.from_crs(4326, epsg, always_xy=True).transform
    xs, ys = zip(*(tr(x, y) for x in (bbox[0], bbox[2]) for y in (bbox[1], bbox[3])))
    b = (math.floor(min(xs) / 10) * 10, math.floor(min(ys) / 10) * 10,
         math.ceil(max(xs) / 10) * 10, math.ceil(max(ys) / 10) * 10)
    return GeoBox.from_bbox(b, crs=f"EPSG:{epsg}", resolution=10)


def _progress(label):
    def wrap(it):
        total = len(it)
        step = max(1, total // 50)
        for k, x in enumerate(it, 1):
            yield x
            if k % step == 0 or k == total:
                print(f"\r  {label}: {k}/{total} parça (%{100 * k // total})", end="", flush=True)
        print()
    return wrap


def cache_folder(bbox, epsg, cache_dir: str = CACHE_DIR):
    import hashlib
    import os
    gbox = make_geobox(bbox, epsg)
    key = hashlib.sha1(f"{epsg}|{tuple(gbox.affine)[:6]}|{tuple(gbox.shape)}".encode()).hexdigest()[:12]
    return gbox, os.path.join(cache_dir, key)


def load_cube_offline(bbox, epsg, start: str, end: str, cache_dir: str = CACHE_DIR) -> Cube:
    """İnternete çıkmadan, yalnızca önbellekteki günlerle çalışır."""
    import glob
    import os
    gbox, folder = cache_folder(bbox, epsg, cache_dir)
    days, arrays, offsets = [], {}, {}
    for f in sorted(glob.glob(os.path.join(folder, "*.npz"))):
        d = date.fromisoformat(os.path.basename(f)[:-4])
        if not (date.fromisoformat(start) <= d <= date.fromisoformat(end)):
            continue
        with np.load(f) as z:
            arrays[d] = {b: z[b] for b in BANDS if b in z.files}
            offsets[d] = check_offset(arrays[d], float(z["offset"]))
        days.append(d)
    print(f"Çevrimdışı: önbellekte {len(days)} gün")
    return Cube(gbox, days, arrays, offsets)


def load_cube(items, bbox, epsg, cache_dir: str = CACHE_DIR, workers: int = 8) -> Cube:
    """Sahneleri önbellekten okur; eksik günleri paralel indirip önbelleğe yazar."""
    import os

    gbox, folder = cache_folder(bbox, epsg, cache_dir)
    os.makedirs(folder, exist_ok=True)

    offsets = offsets_by_day(items)
    by_day: dict[date, list] = {}
    for it in items:
        by_day.setdefault(it.datetime.date(), []).append(it)
    path = lambda d: os.path.join(folder, f"{d.isoformat()}.npz")
    missing = [it for d, its in by_day.items() if not _cached(path(d)) for it in its]
    cached_n = len(by_day) - len({it.datetime.date() for it in missing})
    print(f"{len(by_day)} gün: {cached_n} önbellekte, {len(by_day) - cached_n} indirilecek")

    if missing:
        download_days(missing, gbox, offsets, path, workers)

    days, arrays = [], {}
    for d in sorted(by_day):
        if not os.path.exists(path(d)):
            continue
        with np.load(path(d)) as z:
            arrays[d] = {b: z[b] for b in BANDS if b in z.files}
            offsets[d] = check_offset(arrays[d], float(z["offset"]))
        days.append(d)
    return Cube(gbox, days, arrays, offsets)


def _cached(p) -> bool:
    """Günün dosyası var ve bütün bantları içeriyor mu (eski dosyalarda rededge1 yok)."""
    import os
    if not os.path.exists(p):
        return False
    try:
        with np.load(p) as z:
            return all(b in z.files for b in BANDS)
    except Exception:  # yarım yazılmış dosya
        return False


def download_days(items, gbox, offsets, path, workers: int, batch_days: int = 6,
                  retries: int = 2):
    """Eksik günleri küçük gruplar hâlinde indirir; her grup bitince önbelleğe yazar.
    Bağlantı koparsa grup yeniden denenir; yine olmazsa atlanır ve bir sonraki
    çalıştırmada yalnızca o günler tekrar indirilir."""
    import time
    from odc.stac import configure_rio, load

    # uzak dosyaları daha az istekle oku; geçici ağ hatalarında GDAL kendisi de yeniden dener
    configure_rio(cloud_defaults=True, GDAL_HTTP_MAX_RETRY=5, GDAL_HTTP_RETRY_DELAY=2)

    by_day: dict[date, list] = {}
    for it in items:
        by_day.setdefault(it.datetime.date(), []).append(it)
    days = sorted(by_day)
    groups = [days[i:i + batch_days] for i in range(0, len(days), batch_days)]
    done, failed = 0, []
    for g in groups:
        batch = [it for d in g for it in by_day[d]]
        for attempt in range(retries + 1):
            try:
                ds = load(batch, bands=BANDS, geobox=gbox, groupby="solar_day",
                          resampling={"swir16": "bilinear", "rededge1": "bilinear", "aot": "bilinear",
                                      "*": "nearest"}, pool=workers)
                break
            except Exception as e:  # ağ hatası
                if attempt == retries:
                    ds = None
                    failed.extend(g)
                    print(f"\n  Uyarı: {g[0]}–{g[-1]} indirilemedi ({type(e).__name__}); "
                          f"sonraki çalıştırmada tekrar denenecek")
                else:
                    time.sleep(3 * (attempt + 1))
        if ds is not None:
            for i, t in enumerate(ds.time.values):
                d = t.astype("datetime64[D]").astype(object)
                sl = ds.isel(time=i)
                np.savez_compressed(path(d), **{b: sl[b].values for b in BANDS},
                                    offset=np.array(offsets.get(d, 0.0)))
        done += len(g)
        print(f"\r  İndiriliyor: {done}/{len(days)} gün (%{100 * done // len(days)})",
              end="", flush=True)
    print()
    if failed:
        print(f"  {len(failed)} gün indirilemedi; komutu tekrar çalıştırırsan yalnızca onlar indirilir.")


def check_offset(arrs: dict, offset_dn: float) -> float:
    """Kayıttaki işarete rağmen veri zaten düzeltilmişse ofseti iptal eder.
    Düzeltilmemiş (+1000 eklenmiş) veride geçerli pikseller 1000'in altına inemez;
    kırmızı bandın alt yüzdelik dilimi 1000'in altındaysa veri zaten düzeltilmiştir."""
    if offset_dn == 0:
        return 0.0
    ok = np.isin(arrs["scl"], VALID_SCL) & (arrs["red"] > 0)
    if ok.sum() < 10:
        return offset_dn
    if np.percentile(arrs["red"][ok], 1) < -offset_dn:
        return 0.0
    return offset_dn


def reflectance(arr, offset_dn: float):
    a = np.asarray(arr, dtype="float32").copy()
    a[a <= 0] = np.nan  # 0 = veri yok
    return (a + offset_dn) / 10000.0


def indices_for_time(ds, i: int, offset_dn: float):
    """i'inci tarih için (ndvi, ndmi, gecerli_maske) numpy dizileri."""
    sl = ds.isel(time=i)
    red, nir, swir = (reflectance(sl[b], offset_dn) for b in ("red", "nir", "swir16"))
    with np.errstate(invalid="ignore", divide="ignore"):
        ndvi = (nir - red) / (nir + red)
        ndmi = (nir - swir) / (nir + swir)
    valid = np.isin(sl["scl"], VALID_SCL) & np.isfinite(ndvi)
    return ndvi, ndmi, valid


def ndre_for_time(ds, i: int, offset_dn: float):
    """NDRE = (NIR - kırmızı kenar) / (NIR + kırmızı kenar). Klorofil ve azotla ilişkili;
    gür bitkide NDVI kadar çabuk doymaz. Bant yoksa (eski önbellek) NaN döner."""
    sl = ds.isel(time=i)
    if "rededge1" not in sl:
        return np.full(np.shape(sl["red"]), np.nan, dtype="float32")
    nir, re = (reflectance(sl[b], offset_dn) for b in ("nir", "rededge1"))
    with np.errstate(invalid="ignore", divide="ignore"):
        return (nir - re) / (nir + re)


def haze_metrics(ds, i: int, v: np.ndarray, offset_dn: float):
    """(tarla medyan mavi yansıma, tarla medyan AOT); bant yoksa None."""
    sl = ds.isel(time=i)
    blue = aot = None
    if "blue" in sl and v.any():
        b = reflectance(sl["blue"], offset_dn)[v]
        if np.isfinite(b).any():
            blue = float(np.nanmedian(b))
    if "aot" in sl and v.any():
        a = np.asarray(sl["aot"], dtype="float32")[v]
        a = a[a > 0]
        if a.size:
            aot = float(np.median(a)) / 1000.0  # L2A AOT ölçeği 1/1000
    return blue, aot


def flag_haze(rows, max_aot: float = MAX_AOT, max_rise: float = MAX_BLUE_RISE,
              window: int = 20) -> list[str]:
    """Puslu tarihleri işaretler. Üç kural:
      1. Tarla medyan AOT > max_aot (aerosol / pus)
      2. Mavi yansıma > MAX_BLUE (kar ya da kalın pus; SCL bazen kaçırıyor)
      3. Bitki örtüsü dönemindeyse (komşu günlerin NDVI medyanı > 0.3) mavi yansıma
         ±window gün içindeki diğer günlerin medyanından max_rise kadar yüksek.
         Çıplak toprakta ve hasattan sonra anız kururken mavi doğal olarak arttığı için
         bu kural o dönemde uygulanmaz.
    Puslu tarihin indeksleri boşaltılır (seri, düşüş tespiti ve Kc bu tarihi kullanmaz).
    İşaretlenen tarihleri döner."""
    flagged = []
    ok = [r for r in rows if r["ndvi"] != ""]
    for r in ok:
        d = date.fromisoformat(r["tarih"])
        reason = None
        if r.get("aot", "") != "" and r["aot"] > max_aot:
            reason = f"AOT {r['aot']:.2f}"
        elif r.get("mavi", "") != "" and r["mavi"] > MAX_BLUE:
            reason = f"kar/kalın pus, mavi {r['mavi']:.2f}"
        elif r.get("mavi", "") != "":
            near = [o for o in ok if o is not r and o.get("mavi", "") != "" and o["ndvi"] != ""
                    and abs((date.fromisoformat(o["tarih"]) - d).days) <= window]
            vegetated = len(near) >= 2 and float(np.median([o["ndvi"] for o in near])) > 0.3
            if vegetated:
                rise = r["mavi"] - float(np.median([o["mavi"] for o in near]))
                if rise > max_rise:
                    reason = f"mavi +{rise:.3f}"
        if reason:
            r["puslu"] = 1
            r["not"] = reason
            for k in ("ndvi", "ndmi", "ndvi_p10", "ndvi_p90", "ndre", "ndre_p10", "ndre_p90"):
                r[k] = ""
            flagged.append(r["tarih"])
    return flagged


def time_series(ds, mask: np.ndarray, offsets: dict[date, float], min_valid: float,
                haze: bool = True, max_aot: float = MAX_AOT, max_rise: float = MAX_BLUE_RISE):
    n = int(mask.sum())
    rows = []
    for i, t in enumerate(ds.time.values):
        day = _to_date(t)
        ndvi, ndmi, valid = indices_for_time(ds, i, offsets.get(day, 0.0))
        ndre = ndre_for_time(ds, i, offsets.get(day, 0.0))
        v = valid & mask
        frac = float(v.sum()) / n if n else 0.0
        row = {"tarih": day.isoformat(), "gecerli_oran": round(frac, 2),
               "ndvi": "", "ndmi": "", "ndvi_p10": "", "ndvi_p90": "",
               "ndre": "", "ndre_p10": "", "ndre_p90": "",
               "mavi": "", "aot": "", "puslu": 0, "not": ""}
        if frac >= min_valid:
            blue, aot = haze_metrics(ds, i, v, offsets.get(day, 0.0))
            row["mavi"] = round(blue, 4) if blue is not None else ""
            row["aot"] = round(aot, 3) if aot is not None else ""
            row["ndvi"] = round(float(np.nanmedian(ndvi[v])), 4)
            row["ndmi"] = round(float(np.nanmedian(ndmi[v])), 4)
            row["ndvi_p10"] = round(float(np.nanpercentile(ndvi[v], 10)), 4)
            row["ndvi_p90"] = round(float(np.nanpercentile(ndvi[v], 90)), 4)
            rv = ndre[v]
            if np.isfinite(rv).any():
                row["ndre"] = round(float(np.nanmedian(rv)), 4)
                row["ndre_p10"] = round(float(np.nanpercentile(rv, 10)), 4)
                row["ndre_p90"] = round(float(np.nanpercentile(rv, 90)), 4)
        rows.append(row)
    if haze:
        flag_haze(rows, max_aot, max_rise)
    return rows


def best_scene(ds, mask, offsets, target: date, after: bool, window: int, min_valid: float,
               exclude=()):
    """Olaydan önce (after=False) ya da sonra en yakın, yeterince bulutsuz sahne."""
    n = int(mask.sum())
    best = None
    for i, t in enumerate(ds.time.values):
        day = _to_date(t)
        if day.isoformat() in exclude:
            continue
        gap = (day - target).days
        if (after and not (0 < gap <= window)) or (not after and not (-window <= gap < 0)):
            continue
        ndvi, _, valid = indices_for_time(ds, i, offsets.get(day, 0.0))
        frac = float((valid & mask).sum()) / n if n else 0.0
        if frac < min_valid:
            continue
        if best is None or abs(gap) < abs(best[1]):
            best = (day, gap, ndvi, valid, frac)
    return best


def damage_stats(before_ndvi, after_ndvi, ok_mask) -> dict:
    d = after_ndvi - before_ndvi
    vals = d[ok_mask]
    if vals.size == 0:
        return {"piksel": 0}
    return {
        "piksel": int(vals.size),
        "ndvi_once": float(np.nanmedian(before_ndvi[ok_mask])),
        "ndvi_sonra": float(np.nanmedian(after_ndvi[ok_mask])),
        "degisim_medyan": float(np.nanmedian(vals)),
        "dusus_010_oran": float(np.mean(vals < -0.10)),
        "dusus_020_oran": float(np.mean(vals < -0.20)),
    }


def detect_drops(rows, min_drop: float = 0.10, max_gap: int = 20) -> list[dict]:
    """Ardışık iki bulutsuz gözlem arasında NDVI'ın ani düşüşlerini bulur ve
    olası sebebe göre sınıflar. Kesin teşhis değildir; tarlada bakılacak yeri gösterir."""
    obs = [(date.fromisoformat(r["tarih"]), float(r["ndvi"]),
            float(r["ndvi_p90"]) - float(r["ndvi_p10"])) for r in rows if r["ndvi"] != ""]
    events = []
    for i in range(1, len(obs)):
        (d0, v0, s0), (d1, v1, s1) = obs[i - 1], obs[i]
        gap = (d1 - d0).days
        drop = v0 - v1
        if gap > max_gap or drop < min_drop:
            continue
        rate = -drop / gap
        tur = "ani düşüş: dolu, sel, don ya da hastalık olabilir"
        if i >= 2:
            dp, vp, _ = obs[i - 2]
            if (d0 - dp).days <= 30:
                prior = (v0 - vp) / max((d0 - dp).days, 1)
                if prior < -0.003:  # düşüş zaten başlamıştı
                    tur = ("olgunlaşma sırasında hızlanan düşüş: hasar olabilir"
                           if rate < 2 * prior else "olgunlaşma / kuruma (doğal düşüş)")
        nxt = obs[i + 1] if i + 1 < len(obs) else None
        if tur.startswith("ani") and nxt and (nxt[0] - d1).days <= 30:
            next_rate = (nxt[1] - v1) / max((nxt[0] - d1).days, 1)
            if next_rate <= 0.5 * rate:  # aynı hızda düşmeye devam ediyor
                tur = "düzenli düşüşün başlangıcı: olgunlaşma olabilir"
        if v1 < 0.30 and (nxt is None or nxt[1] < 0.30):
            tur = "hasat ya da biçim olabilir"
        if nxt and (nxt[0] - d1).days <= 15 and nxt[1] - v1 > 0.7 * drop:
            tur = "geçici: bulut / pus kalıntısı olabilir"
        events.append({"once": d0, "sonra": d1, "ndvi_once": v0, "ndvi_sonra": v1,
                       "dusus": drop, "lekeli": (s1 - s0) >= 0.10, "tur": tur})
    return events


def print_events(events):
    if not events:
        print("Belirgin ani düşüş bulunamadı.")
        return
    print("Tespit edilen düşüşler:")
    for e in events:
        leke = "; tarla içinde düzensiz (lekeli) — dolu/sel için tipik" if e["lekeli"] else ""
        print(f"  {e['once']:%d.%m} → {e['sonra']:%d.%m}  NDVI {e['ndvi_once']:.2f} → "
              f"{e['ndvi_sonra']:.2f} (−{e['dusus']:.2f})  {e['tur']}{leke}")


def pick_event(events):
    """Haritalanacak olay: önce 'hasar olabilir' türündekilerden en büyüğü."""
    suspicious = [e for e in events if e["tur"].startswith(("ani", "olgunlaşma sırasında"))]
    pool = suspicious or events
    return max(pool, key=lambda e: e["dusus"]) if pool else None


def scene_on(ds, mask, offsets, day: date):
    for i, t in enumerate(ds.time.values):
        if _to_date(t) == day:
            ndvi, _, valid = indices_for_time(ds, i, offsets.get(day, 0.0))
            frac = float((valid & mask).sum()) / max(int(mask.sum()), 1)
            return (day, 0, ndvi, valid, frac)
    return None


def _to_date(t) -> date:
    if isinstance(t, np.datetime64):
        return t.astype("datetime64[D]").astype(object)
    return t.date() if isinstance(t, datetime) else t


# ----------------------------------------------------------------- çizim
def plot_series(rows, path: str, title: str, events: list[date], detected=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ok = [r for r in rows if r["ndvi"] != ""]
    if not ok:
        return
    x = [date.fromisoformat(r["tarih"]) for r in ok]
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.fill_between(x, [r["ndvi_p10"] for r in ok], [r["ndvi_p90"] for r in ok],
                    alpha=0.15, label="NDVI %10–%90 (tarla içi dağılım)")
    ax.plot(x, [r["ndvi"] for r in ok], "o-", label="NDVI (yeşillik)")
    ax.plot(x, [r["ndmi"] for r in ok], "s-", label="NDMI (su içeriği)")
    re_ok = [r for r in ok if r.get("ndre", "") != ""]
    if re_ok:
        ax.plot([date.fromisoformat(r["tarih"]) for r in re_ok], [r["ndre"] for r in re_ok],
                "^-", color="purple", label="NDRE (klorofil)")
    for e in events:
        ax.axvline(e, color="crimson", ls="--", lw=1)
        ax.text(e, 0.95, f" {e:%d.%m}", color="crimson", va="top")
    for k, ev in enumerate(detected or []):
        ax.annotate("", xy=(ev["sonra"], ev["ndvi_sonra"]), xytext=(ev["once"], ev["ndvi_once"]),
                    arrowprops=dict(arrowstyle="->", color="darkorange", lw=2))
        ax.text(ev["sonra"], ev["ndvi_sonra"] - 0.06, f"{k + 1}", color="darkorange",
                fontweight="bold", ha="center", va="top")
    ax.axhline(0, color="gray", lw=0.5)
    ax.set_ylim(-0.3, 1.0)
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend(loc="lower left")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def plot_damage(before, after, mask, path: str, b_day: date, a_day: date, stats: dict):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    def masked(a):
        return np.ma.masked_where(~mask | ~np.isfinite(a), a)

    fig, axs = plt.subplots(1, 3, figsize=(14, 4.8))
    for ax, arr, ttl, cmap, lim in (
        (axs[0], before, f"Önce · {b_day:%d.%m.%Y}", "YlGn", (0, 1)),
        (axs[1], after, f"Sonra · {a_day:%d.%m.%Y}", "YlGn", (0, 1)),
        (axs[2], after - before, "NDVI değişimi (kırmızı = kayıp)", "RdYlGn", (-0.4, 0.4)),
    ):
        im = ax.imshow(masked(arr), cmap=cmap, vmin=lim[0], vmax=lim[1])
        ax.set_title(ttl)
        ax.set_xticks([]); ax.set_yticks([])
        fig.colorbar(im, ax=ax, fraction=0.046)
    fig.suptitle(f"Tarlanın %{stats['dusus_010_oran'] * 100:.0f}'inde NDVI 0.10'dan fazla, "
                 f"%{stats['dusus_020_oran'] * 100:.0f}'inde 0.20'den fazla düştü (10 m piksel)")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


# ----------------------------------------------------------------- komutlar
def prepare(args, start: str, end: str):
    geom_wgs, epsg = build_geometry(args.lat, args.lon, args.radius, args.geojson)
    minx, miny, maxx, maxy = geom_wgs.bounds
    pad = 0.0005
    bbox = [minx - pad, miny - pad, maxx + pad, maxy + pad]
    if getattr(args, "cevrimdisi", False):
        ds = load_cube_offline(bbox, epsg, start, end)
    else:
        print(f"Arama: {start} → {end}, EPSG:{epsg}")
        items = search_items(bbox, start, end, args.max_cloud)
        print(f"{len(items)} sahne bulundu")
        if not items:
            raise SystemExit("Bu tarih aralığında sahne yok.")
        ds = load_cube(items, bbox, epsg, workers=getattr(args, "workers", 8))
    if not ds.days:
        raise SystemExit("Hiç görüntü indirilemedi; internet bağlantısını kontrol edip tekrar çalıştır.")
    mask = field_mask(ds.odc.geobox, to_utm(geom_wgs, epsg), args.inset)
    print(f"Tarla içinde {int(mask.sum())} piksel (10 m x 10 m)")
    if mask.sum() == 0:
        raise SystemExit("Tarla çok küçük ya da geometri hatalı.")
    return ds, mask, ds.offsets


def series_for(args, ds, mask, offsets):
    return time_series(ds, mask, offsets, args.min_valid,
                       haze=not getattr(args, "pus_kapali", False),
                       max_aot=getattr(args, "max_aot", MAX_AOT))


def cmd_seri(args):
    import csv
    ds, mask, offsets = prepare(args, args.start, args.end)
    rows = series_for(args, ds, mask, offsets)
    with open(args.out + ".csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    ok = [r for r in rows if r["ndvi"] != ""]
    print(f"{len(ok)} / {len(rows)} tarih bulutsuz ve kullanılabilir")
    hazy = [r for r in rows if r.get("puslu")]
    if hazy:
        print("Puslu sayılıp atlanan tarihler: "
              + ", ".join(f"{r['tarih']} ({r['not']})" for r in hazy))
    for r in ok:
        print(f"  {r['tarih']}  NDVI {r['ndvi']:.2f}  NDMI {r['ndmi']:.2f}  (geçerli %{r['gecerli_oran'] * 100:.0f})")
    detected = detect_drops(rows, args.min_drop)
    print_events(detected)
    events = [date.fromisoformat(e) for e in (args.olay or [])]
    plot_series(rows, args.out + ".png", f"Tarla indeksleri, {int(mask.sum())} piksel", events,
                detected)
    print(f"Kaydedildi: {args.out}.csv, {args.out}.png")


def cmd_hasar(args):
    if args.once and args.sonra:
        d0, d1 = date.fromisoformat(args.once), date.fromisoformat(args.sonra)
        ds, mask, offsets = prepare(args, (d0 - timedelta(days=1)).isoformat(),
                                    (d1 + timedelta(days=1)).isoformat())
        b = scene_on(ds, mask, offsets, d0)
        a = scene_on(ds, mask, offsets, d1)
        if not b or not a:
            have = ", ".join(str(d) for d in ds.days)
            raise SystemExit(f"Bu tarihlerden birinde görüntü yok. Elimdeki günler: {have}")
    elif args.olay:
        ev = date.fromisoformat(args.olay)
        start = (ev - timedelta(days=args.window)).isoformat()
        end = (ev + timedelta(days=args.window)).isoformat()
        ds, mask, offsets = prepare(args, start, end)
        hazy = {r["tarih"] for r in series_for(args, ds, mask, offsets) if r.get("puslu")}
        b = best_scene(ds, mask, offsets, ev, after=False, window=args.window,
                       min_valid=args.min_valid, exclude=hazy)
        a = best_scene(ds, mask, offsets, ev, after=True, window=args.window,
                       min_valid=args.min_valid, exclude=hazy)
        if not b or not a:
            raise SystemExit(f"Olayın {args.window} gün öncesinde ve sonrasında bulutsuz görüntü "
                             f"bulunamadı; --window değerini büyütmeyi dene.")
    else:
        if not args.start or not args.end:
            raise SystemExit("--olay vermezsen --start ve --end ile aranacak dönemi ver.")
        ds, mask, offsets = prepare(args, args.start, args.end)
        rows = series_for(args, ds, mask, offsets)
        detected = detect_drops(rows, args.min_drop)
        print_events(detected)
        ev_ = pick_event(detected)
        if not ev_:
            raise SystemExit("Haritalanacak bir düşüş yok.")
        print(f"\nHaritalanan: {ev_['once']:%d.%m.%Y} → {ev_['sonra']:%d.%m.%Y}")
        b = scene_on(ds, mask, offsets, ev_["once"])
        a = scene_on(ds, mask, offsets, ev_["sonra"])
    ok = mask & b[3] & a[3]
    stats = damage_stats(b[2], a[2], ok)
    print(f"Önce:  {b[0]}, tarlanın %{b[4] * 100:.0f}'i bulutsuz")
    print(f"Sonra: {a[0]}, tarlanın %{a[4] * 100:.0f}'i bulutsuz")
    print(f"NDVI medyan: {stats['ndvi_once']:.2f} → {stats['ndvi_sonra']:.2f} "
          f"(değişim {stats['degisim_medyan']:+.2f})")
    print(f"NDVI'ı 0.10'dan fazla düşen alan: %{stats['dusus_010_oran'] * 100:.0f}")
    print(f"NDVI'ı 0.20'den fazla düşen alan: %{stats['dusus_020_oran'] * 100:.0f}")
    print("Not: Olgunlaşma döneminde NDVI doğal olarak da düşer; sonucu aynı dönemdeki "
          "komşu, hasar görmemiş bir tarlayla karşılaştırmak en güvenilir yoldur.")
    plot_damage(b[2], a[2], ok, args.out + ".png", b[0], a[0], stats)
    print(f"Kaydedildi: {args.out}.png")


def _outline_px(geom_utm, affine, r0, c0):
    """Tarla sınırını kırpılmış görüntünün piksel koordinatlarına çevirir (imshow için)."""
    inv = ~affine
    polys = [geom_utm] if geom_utm.geom_type == "Polygon" else list(geom_utm.geoms)
    out = []
    for poly in polys:
        pts = [inv * (x, y) for x, y in poly.exterior.coords]
        out.append(([c - c0 - 0.5 for c, _ in pts], [r - r0 - 0.5 for _, r in pts]))
    return out


def cmd_goruntu(args):
    """Her bulutsuz tarih için NDVI ve NDMI haritası, bir özet sayfası ve animasyon."""
    import csv
    import os

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ds, mask, offsets = prepare(args, args.start, args.end)
    geom_wgs, epsg = build_geometry(args.lat, args.lon, args.radius, args.geojson)
    geom_utm = to_utm(geom_wgs, epsg)
    gb = ds.odc.geobox
    full = field_mask(gb, geom_utm, 0)
    rr, cc = np.where(full)
    r0, r1 = max(rr.min() - 3, 0), min(rr.max() + 4, full.shape[0])
    c0, c1 = max(cc.min() - 3, 0), min(cc.max() + 4, full.shape[1])
    outline = _outline_px(geom_utm, gb.affine, r0, c0)
    inside = full[r0:r1, c0:c1]
    folder = args.out
    os.makedirs(folder, exist_ok=True)

    def show(ax, arr, valid, cmap, vmin, vmax):
        bg = np.where(inside & ~valid, 0.5, np.nan)  # tarla içinde bulutlu piksel: gri
        ax.imshow(bg, cmap="Greys", vmin=0, vmax=1, interpolation="nearest")
        im = ax.imshow(np.ma.masked_where(~(inside & valid), arr), cmap=cmap,
                       vmin=vmin, vmax=vmax, interpolation="nearest")
        for xs, ys in outline:
            ax.plot(xs, ys, color="black", lw=1)
        ax.set_xticks([]); ax.set_yticks([])
        ax.set_xlim(-0.5, inside.shape[1] - 0.5); ax.set_ylim(inside.shape[0] - 0.5, -0.5)
        return im

    kept, index = [], []
    n = int(mask.sum())
    hazy = {r["tarih"]: r["not"] for r in series_for(args, ds, mask, offsets) if r.get("puslu")}
    for i, d in enumerate(ds.days):
        if d.isoformat() in hazy and not args.hepsi:
            continue
        ndvi, ndmi, valid = indices_for_time(ds, i, offsets.get(d, 0.0))
        ndre = ndre_for_time(ds, i, offsets.get(d, 0.0))
        frac = float((valid & mask).sum()) / n if n else 0.0
        if frac < args.min_valid and not args.hepsi:
            continue
        nv, nm, nr, va = (a[r0:r1, c0:c1] for a in (ndvi, ndmi, ndre, valid))
        sel = inside & va
        med_v = float(np.nanmedian(nv[sel])) if sel.any() else float("nan")
        med_m = float(np.nanmedian(nm[sel])) if sel.any() else float("nan")
        has_re = bool(np.isfinite(nr[sel]).any()) if sel.any() else False
        med_r = float(np.nanmedian(nr[sel])) if has_re else float("nan")

        def stretch(a, lo, hi):
            """--goreli: renk aralığı o tarihin kendi dağılımına göre (tarla içi farkı büyütür)."""
            if not args.goreli or not sel.any():
                return lo, hi
            p2, p98 = np.nanpercentile(a[sel], [2, 98])
            return float(p2), float(max(p98, p2 + 0.05))

        fig, axs = plt.subplots(1, 3 if has_re else 2, figsize=(15 if has_re else 10, 5))
        im1 = show(axs[0], nv, va, "RdYlGn", *stretch(nv, 0, 1))
        axs[0].set_title(f"NDVI (yeşillik) · medyan {med_v:.2f}")
        fig.colorbar(im1, ax=axs[0], fraction=0.046)
        if has_re:
            # renk aralığı tarihin kendi dağılımına göre: tarla içi farkı göstermek için
            lo, hi = np.nanpercentile(nr[sel], [2, 98])
            im3 = show(axs[1], nr, va, "RdYlGn", float(lo), float(max(hi, lo + 0.05)))
            axs[1].set_title(f"NDRE (klorofil) · medyan {med_r:.2f}")
            fig.colorbar(im3, ax=axs[1], fraction=0.046)
        im2 = show(axs[-1], nm, va, "BrBG", *stretch(nm, -0.3, 0.6))
        axs[-1].set_title(f"NDMI (bitkideki su) · medyan {med_m:.2f}")
        fig.colorbar(im2, ax=axs[-1], fraction=0.046)
        fig.suptitle(f"{d:%d.%m.%Y} · bulutsuz %{frac * 100:.0f} · gri = bulut/gölge"
                     + (" · renkler bu tarihe göre ölçekli" if args.goreli else "")
                     + (f" · PUSLU ({hazy[d.isoformat()]})" if d.isoformat() in hazy else ""))
        fig.tight_layout()
        png = os.path.join(folder, f"{d.isoformat()}.png")
        fig.savefig(png, dpi=110)
        plt.close(fig)

        if args.geotiff:
            import rasterio
            from rasterio.transform import Affine
            tf = gb.affine * Affine.translation(c0, r0)
            prof = dict(driver="GTiff", height=nv.shape[0], width=nv.shape[1], count=3,
                        dtype="float32", crs=f"EPSG:{epsg}", transform=tf, nodata=np.nan)
            with rasterio.open(os.path.join(folder, f"{d.isoformat()}.tif"), "w", **prof) as dst:
                dst.write(np.where(va, nv, np.nan).astype("float32"), 1)
                dst.write(np.where(va, nm, np.nan).astype("float32"), 2)
                dst.set_band_description(1, "NDVI")
                dst.set_band_description(2, "NDMI")
                dst.write(np.where(va, nr, np.nan).astype("float32"), 3)
                dst.set_band_description(3, "NDRE")

        kept.append((d, nv, va, png, nr))
        index.append({"tarih": d.isoformat(), "bulutsuz_oran": round(frac, 2),
                      "ndvi_medyan": round(med_v, 4), "ndmi_medyan": round(med_m, 4),
                      "ndre_medyan": round(med_r, 4) if has_re else "",
                      "dosya": os.path.basename(png)})
        print(f"\r  Harita: {len(kept)} tarih", end="", flush=True)
    print()
    if not kept:
        raise SystemExit("Bulutsuz tarih yok.")

    with open(os.path.join(folder, "liste.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(index[0].keys()))
        w.writeheader(); w.writerows(index)

    # özet sayfaları: bütün tarihlerin haritası yan yana
    def summary(items, pick, vrange, title, name):
        cols = min(8, len(items))
        rows_n = math.ceil(len(items) / cols)
        h = inside.shape[0] / inside.shape[1]
        fig, axs = plt.subplots(rows_n, cols, figsize=(2.2 * cols, 2.2 * h * rows_n + 0.8),
                                squeeze=False)
        for k, ax in enumerate(axs.flat):
            if k < len(items):
                it = items[k]
                arr = pick(it)
                lo, hi = vrange(arr, it[2])
                show(ax, arr, it[2], "RdYlGn", lo, hi)
                ax.set_title(f"{it[0]:%d.%m.%y}", fontsize=9)
            else:
                ax.axis("off")
        fig.suptitle(title, y=0.995)
        fig.tight_layout(rect=(0, 0, 1, 0.975))
        fig.savefig(os.path.join(folder, name), dpi=110)
        plt.close(fig)

    def rng(a, v):
        lo, hi = np.nanpercentile(a[inside & v], [2, 98])
        return float(lo), float(max(hi, lo + 0.05))

    summary(kept, lambda it: it[1], rng if args.goreli else (lambda a, v: (0, 1)),
            "NDVI, sezon boyunca" + (" (her tarih kendi aralığında)" if args.goreli
                                     else " (kırmızı = çıplak/kuru, yeşil = gür)"), "ozet_ndvi.png")
    with_re = [it for it in kept if np.isfinite(it[4][inside & it[2]]).any()]
    if with_re:
        summary(with_re, lambda it: it[4], rng,
                "NDRE, sezon boyunca (her tarih kendi aralığında: tarla içi farkı gösterir)",
                "ozet_ndre.png")

    # animasyon
    try:
        from PIL import Image
        frames = [Image.open(it[3]).convert("P", palette=Image.ADAPTIVE) for it in kept]
        frames[0].save(os.path.join(folder, "animasyon.gif"), save_all=True,
                       append_images=frames[1:], duration=args.sure, loop=0)
        gif = ", animasyon.gif"
    except Exception as e:  # Pillow yoksa animasyon atlanır
        gif = f" (animasyon yapılamadı: {type(e).__name__})"
    print(f"Kaydedildi: {folder}/ — {len(kept)} tarih haritası, ozet_ndvi.png"
          + (", ozet_ndre.png" if with_re else "") + f", liste.csv{gif}"
          + (", GeoTIFF dosyaları" if args.geotiff else ""))


# ----------------------------------------------------------------- fenoloji
def _crossing(t, y, i_from, step, thr):
    """i_from'dan step yönünde ilerleyip y'nin thr altına indiği ilk aralığı bulur,
    geçiş gününü doğrusal olarak hesaplar. Bulamazsa NaN."""
    i = i_from
    while 0 <= i + step < len(y):
        j = i + step
        if y[j] < thr:
            return t[i] + (t[j] - t[i]) * (y[i] - thr) / (y[i] - y[j])
        i = j
    return np.nan


def pixel_phenology(t, y, frac: float = 0.5, min_obs: int = 6, dip: float = 0.08):
    """Tek pikselin NDVI serisinden (yeşerme, zirve, sararma) günleri (ordinal, float).
    Yeşerme: zirveden geriye giderken NDVI'ın taban ile zirve arasındaki `frac` seviyesinin
    altına indiği an. Sararma: zirveden sonra aynı seviyenin altına ilk indiği an.
    Komşularının ikisinden de `dip` kadar düşük tekil gözlemler (bulut kalıntısı) atılır."""
    t, y = np.asarray(t, float), np.asarray(y, float)
    if len(y) >= 3:
        keep = np.ones(len(y), bool)
        for k in range(1, len(y) - 1):
            if y[k] < y[k - 1] - dip and y[k] < y[k + 1] - dip:
                keep[k] = False
        t, y = t[keep], y[keep]
    if len(y) < min_obs:
        return np.nan, np.nan, np.nan
    ys = y.copy()  # 3'lü hareketli medyan: zirveyi tek bir gürültülü gözlem belirlemesin
    for k in range(1, len(y) - 1):
        ys[k] = np.median(y[k - 1:k + 2])
    ip = int(np.argmax(ys))
    peak = ys[ip]
    base0 = ys[:ip + 1].min()
    base1 = ys[ip:].min()
    up = sen = np.nan
    if peak - base0 > 0.2:
        up = _crossing(t, ys, ip, -1, base0 + frac * (peak - base0))
    if peak - base1 > 0.2:
        sen = _crossing(t, ys, ip, +1, base1 + frac * (peak - base1))
    return up, t[ip], sen


def phenology_maps(ds, mask, offsets, exclude=()):
    """Tarla içindeki her piksel için yeşerme, zirve ve sararma günü (ordinal) haritaları."""
    days, stack, valid = [], [], []
    for i, d in enumerate(ds.days):
        if d.isoformat() in exclude:
            continue
        nv, _, va = indices_for_time(ds, i, offsets.get(d, 0.0))
        if not (va & mask).any():
            continue
        days.append(d.toordinal()); stack.append(nv); valid.append(va)
    t = np.array(days, float)
    stack, valid = np.array(stack), np.array(valid)
    out = np.full((3,) + mask.shape, np.nan)
    for r, c in zip(*np.where(mask)):
        ok = valid[:, r, c] & np.isfinite(stack[:, r, c])
        out[:, r, c] = pixel_phenology(t[ok], stack[ok, r, c])
    return out  # [yeşerme, zirve, sararma]


def _ord_to_str(x):
    return date.fromordinal(int(round(x))).strftime("%d.%m.%Y") if np.isfinite(x) else "—"


def cmd_fenoloji(args):
    """Piksel bazında yeşerme / zirve / sararma tarihleri ve tarla medyanından sapma haritası."""
    import csv
    import os

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ds, mask, offsets = prepare(args, args.start, args.end)
    hazy = {r["tarih"] for r in series_for(args, ds, mask, offsets) if r.get("puslu")}
    if hazy:
        print("Puslu tarihler kullanılmadı: " + ", ".join(sorted(hazy)))
    ph = phenology_maps(ds, mask, offsets, hazy)
    names = ["yeşerme", "zirve", "sararma"]
    med = [float(np.nanmedian(ph[k][mask])) if np.isfinite(ph[k][mask]).any() else np.nan
           for k in range(3)]
    n = int(mask.sum())
    print(f"\nTarla medyanı ({n} piksel):")
    for k in range(3):
        ok = np.isfinite(ph[k][mask]).sum()
        print(f"  {names[k]:8s} {_ord_to_str(med[k])}   (%{100 * ok / n:.0f} pikselde bulundu)")
    green = ph[2] - ph[0]
    summary = {}
    if np.isfinite(med[2]):
        dev = (ph[2] - med[2])[mask]
        dev = dev[np.isfinite(dev)]
        early = float((dev <= -args.esik).mean())
        late = float((dev >= args.esik).mean())
        p10, p90 = np.percentile(dev, [10, 90])
        print(f"\nSararma: tarlanın %{early * 100:.0f}'i medyandan {args.esik:.0f}+ gün ERKEN, "
              f"%{late * 100:.0f}'i {args.esik:.0f}+ gün GEÇ sarardı "
              f"(%10–%90 aralığı {p10:+.0f} / {p90:+.0f} gün)")
        summary.update(sararma_erken_oran=round(early, 3), sararma_gec_oran=round(late, 3),
                       sararma_p10_gun=round(float(p10), 1), sararma_p90_gun=round(float(p90), 1))
    if np.isfinite(green[mask]).any():
        g = green[mask][np.isfinite(green[mask])]
        print(f"Yeşil kalma süresi (yeşermeden sararmaya): medyan {np.median(g):.0f} gün, "
              f"%10–%90 {np.percentile(g, 10):.0f}–{np.percentile(g, 90):.0f} gün")
        summary["yesil_sure_medyan_gun"] = round(float(np.median(g)), 1)

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out + ".csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["olcu", "deger"])
        for k in range(3):
            w.writerow([f"{names[k]}_medyan", _ord_to_str(med[k])])
        for k, v in summary.items():
            w.writerow([k, v])

    # harita
    geom_wgs, epsg = build_geometry(args.lat, args.lon, args.radius, args.geojson)
    geom_utm = to_utm(geom_wgs, epsg)
    full = field_mask(ds.odc.geobox, geom_utm, 0)
    rr, cc = np.where(full)
    r0, r1 = max(rr.min() - 3, 0), min(rr.max() + 4, full.shape[0])
    c0, c1 = max(cc.min() - 3, 0), min(cc.max() + 4, full.shape[1])
    outline = _outline_px(geom_utm, ds.odc.geobox.affine, r0, c0)
    m = mask[r0:r1, c0:c1]
    panels = [(ph[0] - med[0], f"Yeşerme · medyan {_ord_to_str(med[0])}", "RdBu"),
              (ph[2] - med[2], f"Sararma · medyan {_ord_to_str(med[2])}", "RdBu"),
              (green - np.nanmedian(green[mask]), "Yeşil kalma süresi", "RdBu")]
    fig, axs = plt.subplots(1, 3, figsize=(15, 5))
    for ax, (arr, ttl, cmap) in zip(axs, panels):
        a = arr[r0:r1, c0:c1]
        im = ax.imshow(np.ma.masked_where(~m | ~np.isfinite(a), a), cmap=cmap,
                       vmin=-args.aralik, vmax=args.aralik, interpolation="nearest")
        for xs, ys in outline:
            ax.plot(xs, ys, color="black", lw=1)
        ax.set_title(ttl)
        ax.set_xticks([]); ax.set_yticks([])
        fig.colorbar(im, ax=ax, fraction=0.046, label="medyandan fark, gün")
    fig.suptitle("Kırmızı = erken (yeşerme/sararma) ya da kısa; mavi = geç ya da uzun")
    fig.tight_layout()
    fig.savefig(args.out + ".png", dpi=120)
    plt.close(fig)
    if args.geotiff:
        import rasterio
        from rasterio.transform import Affine
        tf = ds.odc.geobox.affine * Affine.translation(c0, r0)
        with rasterio.open(args.out + ".tif", "w", driver="GTiff", height=r1 - r0, width=c1 - c0,
                           count=3, dtype="float32", crs=f"EPSG:{epsg}", transform=tf,
                           nodata=np.nan) as dst:
            for k in range(3):
                dst.write(np.where(m, ph[k][r0:r1, c0:c1], np.nan).astype("float32"), k + 1)
                dst.set_band_description(k + 1, f"{names[k]} (gün, ordinal)")
    print(f"Kaydedildi: {args.out}.png, {args.out}.csv" + (f", {args.out}.tif" if args.geotiff else ""))


def main(argv=None):
    p = argparse.ArgumentParser(description="Tarla uydu analizi (Sentinel-2)")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--lat", type=float)
        sp.add_argument("--lon", type=float)
        sp.add_argument("--geojson", help="Tarla sınırı (WGS84 GeoJSON)")
        sp.add_argument("--radius", type=float, default=30, help="Nokta modunda yarıçap, m")
        sp.add_argument("--inset", type=float, default=10, help="Sınırdan içeri çekme, m")
        sp.add_argument("--max-cloud", type=float, default=60,
                        help="Sahne bulut üst sınırı (%%); tarla üstündeki bulut ayrıca piksel bazında ayıklanır")
        sp.add_argument("--workers", type=int, default=8, help="Paralel indirme sayısı")
        sp.add_argument("--min-valid", type=float, default=0.6,
                        help="Bir tarihin sayılması için gereken bulutsuz piksel oranı")
        sp.add_argument("--min-drop", type=float, default=0.10,
                        help="Ani düşüş sayılacak en küçük NDVI farkı")
        sp.add_argument("--cevrimdisi", action="store_true",
                        help="İnternete çıkma; yalnızca önbellekteki görüntüleri kullan")
        sp.add_argument("--pus-kapali", action="store_true",
                        help="Pus filtresini kapat (puslu tarihler de kullanılır)")
        sp.add_argument("--max-aot", type=float, default=MAX_AOT,
                        help="Puslu sayılacak tarla medyan AOT eşiği")

    s = sub.add_parser("seri", help="NDVI / NDMI zaman serisi")
    common(s)
    s.add_argument("--start", required=True)
    s.add_argument("--end", default=date.today().isoformat())
    s.add_argument("--olay", action="append", help="Grafikte işaretlenecek tarih (birden fazla olabilir)")
    s.add_argument("--out", default="tarla_seri")
    s.set_defaults(func=cmd_seri)

    h = sub.add_parser("hasar", help="Olay öncesi / sonrası NDVI karşılaştırması")
    common(h)
    h.add_argument("--olay", help="Olay tarihi biliniyorsa, ör. 2026-05-20; "
                                  "verilmezse --start/--end aralığında model kendisi arar")
    h.add_argument("--start")
    h.add_argument("--end")
    h.add_argument("--once", help="Karşılaştırılacak ilk görüntünün tarihi (seri çıktısından)")
    h.add_argument("--sonra", help="Karşılaştırılacak ikinci görüntünün tarihi")
    h.add_argument("--window", type=int, default=20, help="Olayın kaç gün öncesine/sonrasına bakılır")
    h.add_argument("--out", default="hasar_harita")
    h.set_defaults(func=cmd_hasar)

    g = sub.add_parser("goruntu", help="Her tarih için NDVI / NDMI haritaları, özet ve animasyon")
    common(g)
    g.add_argument("--start", required=True)
    g.add_argument("--end", default=date.today().isoformat())
    g.add_argument("--out", default="tarla_goruntuler", help="Çıktı klasörü")
    g.add_argument("--hepsi", action="store_true", help="Bulutlu tarihleri de kaydet")
    g.add_argument("--geotiff", action="store_true", help="Her tarih için GeoTIFF de yaz (QGIS vb.)")
    g.add_argument("--sure", type=int, default=700, help="Animasyonda kare süresi, ms")
    g.add_argument("--goreli", action="store_true",
                   help="NDVI ve NDMI renklerini de her tarihin kendi aralığına göre ölçekle "
                        "(NDRE her zaman böyle); tarla içi farkı karşılaştırmak için")
    g.set_defaults(func=cmd_goruntu)

    f = sub.add_parser("fenoloji", help="Piksel bazında yeşerme / sararma tarihi haritası")
    common(f)
    f.add_argument("--start", required=True, help="Sezon başı (ekimden önce)")
    f.add_argument("--end", required=True, help="Sezon sonu (hasattan sonra)")
    f.add_argument("--esik", type=float, default=5, help="Erken/geç sayılacak gün farkı")
    f.add_argument("--aralik", type=float, default=15, help="Haritada renk aralığı, ± gün")
    f.add_argument("--geotiff", action="store_true")
    f.add_argument("--out", default="tarla_fenoloji")
    f.set_defaults(func=cmd_fenoloji)

    args = p.parse_args(argv)
    if not args.geojson and (args.lat is None or args.lon is None):
        p.error("--lat/--lon ya da --geojson gerekli")
    args.func(args)


if __name__ == "__main__":
    main()
