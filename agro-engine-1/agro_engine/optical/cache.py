"""Downloading Sentinel-2 scenes and the per-day .npz cache.

The cache folder is named with the grid's identifier (see field.geometry.grid_key);
the same field uses the same folder on every run.

If one of the base bands is missing from a day's file, that day is downloaded from scratch. If only the
biophysical bands are missing (downloaded with an old version), only those are downloaded and added
to the file; there is no need to re-download all the scenes of past seasons.

Besides the band arrays, the file stores: the BOA offset, the satellite's name (S2A/B/C/D) and the scene
angles (for the biophysical model). For old days without angles the angles are
approximated from date and location.
"""
from __future__ import annotations

import glob
import os
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date

import numpy as np

from ..config import (S2_BANDS, S2_BIOPHYS_BANDS, S2_CACHE_DIR, S2_CORE_BANDS, S2_MASK_BANDS,
                      S2_RESAMPLING, VALID_SCL)
from ..errors import AgroError
from ..field.geometry import grid_key, make_geobox
from ..reporting import SILENT, Reporter
from .biophys import Angles

ANGLE_KEYS = ("sun_zenith", "sun_azimuth", "view_zenith", "view_azimuth")


@dataclass
class DayMeta:
    platform: str | None = None
    angles: Angles | None = None


@dataclass
class Cube:
    """Downloaded scenes: band arrays per day, the BOA offset and scene information."""
    geobox: object
    days: list[date]
    arrays: dict[date, dict[str, np.ndarray]]
    offsets: dict[date, float] = field(default_factory=dict)
    meta: dict[date, DayMeta] = field(default_factory=dict)

    def bands(self, i: int) -> dict[str, np.ndarray]:
        return self.arrays[self.days[i]]

    def offset(self, i: int) -> float:
        return self.offsets.get(self.days[i], 0.0)

    def day_meta(self, i: int) -> DayMeta:
        return self.meta.get(self.days[i], DayMeta())


def cache_folder(bbox, epsg, cache_dir: str = S2_CACHE_DIR):
    gbox = make_geobox(bbox, epsg)
    return gbox, os.path.join(cache_dir, grid_key(gbox, epsg))


def missing_bands(path: str) -> list[str]:
    """Bands missing from the day's file (all of them if the file is missing or corrupt)."""
    if not os.path.exists(path):
        return list(S2_BANDS)
    try:
        with np.load(path) as z:
            have = set(z.files)
    except Exception:  # half-written file
        return list(S2_BANDS)
    if not all(b in have for b in S2_CORE_BANDS):
        return list(S2_BANDS)
    return [b for b in S2_BIOPHYS_BANDS if b not in have]


def is_cached(path: str) -> bool:
    """Does the day's file exist and contain all its bands."""
    return not missing_bands(path)


def _read(path: str) -> tuple[dict[str, np.ndarray], float, DayMeta]:
    with np.load(path) as z:
        arrs = {b: z[b] for b in S2_BANDS + S2_MASK_BANDS if b in z.files}
        meta = DayMeta()
        if "platform" in z.files:
            meta.platform = str(z["platform"]) or None
        if all(k in z.files for k in ANGLE_KEYS):
            vals = [float(z[k]) for k in ANGLE_KEYS]
            if all(np.isfinite(vals)):
                approx = bool(z["angles_approx"]) if "angles_approx" in z.files else False
                meta.angles = Angles(*vals, approximate=approx)
        return arrs, check_offset(arrs, float(z["offset"])), meta


def _write(path: str, arrays: dict, offset: float, meta: DayMeta) -> None:
    extra = {"offset": np.array(offset), "platform": np.array(meta.platform or "")}
    if meta.angles is not None:
        a = meta.angles
        extra.update(sun_zenith=np.array(a.sun_zenith), sun_azimuth=np.array(a.sun_azimuth),
                     view_zenith=np.array(a.view_zenith), view_azimuth=np.array(a.view_azimuth),
                     angles_approx=np.array(a.approximate))
    tmp = path + ".tmp.npz"
    np.savez_compressed(tmp, **arrays, **extra)
    os.replace(tmp, path)


def attach_band(path: str, name: str, array: np.ndarray) -> None:
    """Adds a band produced externally to the day's cache file (e.g. "fmask" for Fmask 4 classes,
    "cs_cdf" for CloudScore+). The array must be on the same grid as the day's other bands.
    If the same name exists it is overwritten. If the day is downloaded from scratch (a base band is missing) this band is deleted."""
    if name not in S2_MASK_BANDS:
        raise AgroError(f"'{name}' eklenebilir bir bant değil ({', '.join(S2_MASK_BANDS)}).")
    with np.load(path) as z:
        data = {k: z[k] for k in z.files}
    if np.shape(array) != data["red"].shape:
        raise AgroError(f"'{name}' boyutu {np.shape(array)}, günün ızgarası {data['red'].shape}; "
                        "aynı ızgaraya (tarla sınırları + EPSG) yeniden örneklenmeli.")
    data[name] = np.asarray(array)
    tmp = path + ".tmp.npz"
    np.savez_compressed(tmp, **data)
    os.replace(tmp, path)


def check_offset(arrs: dict, offset_dn: float) -> float:
    """Cancels the offset if the data has already been corrected despite the flag in the record.
    In uncorrected data (+1000 added), valid pixels cannot go below 1000;
    if the lower percentile of the red band is below 1000, the data has already been corrected."""
    if offset_dn == 0:
        return 0.0
    ok = np.isin(arrs["scl"], VALID_SCL) & (arrs["red"] > 0)
    if ok.sum() < 10:
        return offset_dn
    if np.percentile(arrs["red"][ok], 1) < -offset_dn:
        return 0.0
    return offset_dn


def load_cube_offline(bbox, epsg, start: str, end: str, cache_dir: str = S2_CACHE_DIR,
                      reporter: Reporter = SILENT) -> Cube:
    """Works without going online, using only the days in the cache."""
    gbox, folder = cache_folder(bbox, epsg, cache_dir)
    cube = Cube(gbox, [], {}, {}, {})
    for f in sorted(glob.glob(os.path.join(folder, "*.npz"))):
        name = os.path.basename(f)[:-4]
        if name.endswith(".tmp"):
            continue
        d = date.fromisoformat(name)
        if not (date.fromisoformat(start) <= d <= date.fromisoformat(end)):
            continue
        cube.arrays[d], cube.offsets[d], cube.meta[d] = _read(f)
        cube.days.append(d)
    reporter.info(f"Çevrimdışı: önbellekte {len(cube.days)} gün")
    return cube


def load_cube(items, bbox, epsg, cache_dir: str = S2_CACHE_DIR, workers: int = 8,
              reporter: Reporter = SILENT) -> Cube:
    """Reads scenes from the cache; downloads the missing days (or only the missing bands)
    and writes them to the cache."""
    from .stac import offsets_by_day

    gbox, folder = cache_folder(bbox, epsg, cache_dir)
    os.makedirs(folder, exist_ok=True)
    offsets = offsets_by_day(items)
    by_day: dict[date, list] = {}
    for it in items:
        by_day.setdefault(it.datetime.date(), []).append(it)
    path = lambda d: os.path.join(folder, f"{d.isoformat()}.npz")

    todo: dict[date, list[str]] = {}
    for d, its in by_day.items():
        # bands that are not in the scene are not requested (scenes with old or missing assets)
        available = [b for b in missing_bands(path(d)) if all(b in it.assets for it in its)]
        if available:
            todo[d] = available
    full = sum(1 for d in todo if set(todo[d]) >= set(S2_CORE_BANDS))
    partial = len(todo) - full
    reporter.info(f"{len(by_day)} gün: {len(by_day) - len(todo)} önbellekte, {full} indirilecek"
                  + (f", {partial} günde yalnızca biyofiziksel bantlar eklenecek" if partial else ""))
    if todo:
        lon, lat = (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2
        download_days({d: by_day[d] for d in todo}, todo, gbox, offsets, path, workers, (lat, lon),
                      reporter=reporter)

    cube = Cube(gbox, [], {}, {}, {})
    for d in sorted(by_day):
        if os.path.exists(path(d)):
            cube.arrays[d], cube.offsets[d], cube.meta[d] = _read(path(d))
            cube.days.append(d)
    return cube


def _day_meta(items, latlon) -> DayMeta:
    from .angles import from_item
    it = items[0]
    return DayMeta(platform=it.properties.get("platform"), angles=from_item(it, *latlon))


def download_days(by_day: dict, bands_by_day: dict, gbox, offsets, path, workers: int, latlon,
                  batch_days: int = 6, retries: int = 2, reporter: Reporter = SILENT):
    """Downloads the missing days in small groups, so that days missing the same bands are together;
    writes to the cache when each group is done. For days where only part is missing,
    the new bands are merged with the existing file. If the connection drops the group is retried;
    if that fails too it is skipped, and on the next run only those days are downloaded again."""
    from odc.stac import configure_rio, load

    # read remote files with fewer requests; GDAL itself also retries on temporary network errors
    configure_rio(cloud_defaults=True, GDAL_HTTP_MAX_RETRY=5, GDAL_HTTP_RETRY_DELAY=2)

    by_bands: dict[tuple, list[date]] = {}
    for d in sorted(by_day):
        by_bands.setdefault(tuple(bands_by_day[d]), []).append(d)
    groups = [(bands, days[i:i + batch_days]) for bands, days in by_bands.items()
              for i in range(0, len(days), batch_days)]
    total = sum(len(g) for _, g in groups)
    done, failed = 0, []
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for bands, g in groups:
            batch = [it for d in g for it in by_day[d]]
            metas = dict(zip(g, pool.map(lambda d: _day_meta(by_day[d], latlon), g)))
            ds = None
            for attempt in range(retries + 1):
                try:
                    ds = load(batch, bands=list(bands), geobox=gbox, groupby="solar_day",
                              resampling=S2_RESAMPLING, pool=workers)
                    break
                except Exception as e:  # network error
                    if attempt == retries:
                        failed.extend(g)
                        reporter.info(f"\n  Uyarı: {g[0]}–{g[-1]} indirilemedi ({type(e).__name__}); "
                                      f"sonraki çalıştırmada tekrar denenecek")
                    else:
                        time.sleep(3 * (attempt + 1))
            if ds is not None:
                for i, t in enumerate(ds.time.values):
                    d = t.astype("datetime64[D]").astype(object)
                    sl = ds.isel(time=i)
                    new = {b: sl[b].values for b in bands}
                    meta = metas.get(d, DayMeta())
                    if os.path.exists(path(d)) and not set(S2_CORE_BANDS) <= set(bands):
                        old, _, old_meta = _read(path(d))
                        new = {**old, **new}
                        meta = DayMeta(meta.platform or old_meta.platform, meta.angles or old_meta.angles)
                    _write(path(d), new, offsets.get(d, 0.0), meta)
            done += len(g)
            reporter.progress("İndiriliyor (gün)", done, total)
    if failed:
        reporter.info(f"  {len(failed)} gün indirilemedi; komutu tekrar çalıştırırsan "
                      f"yalnızca onlar indirilir.")
