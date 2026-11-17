"""Sentinel-1 geçişlerinin indirilmesi ve geçiş başına .npz önbelleği."""
from __future__ import annotations

import glob
import os
import time
from dataclasses import dataclass

import numpy as np

from ..config import S1_CACHE_DIR
from ..field.geometry import grid_key, make_geobox
from ..reporting import SILENT, Reporter
from .stac import acq_key, signed


@dataclass
class Acquisition:
    key: str            # "2026-07-06_asc14"
    vv: np.ndarray      # doğrusal güç
    vh: np.ndarray


def _folder(bbox, epsg, cache_dir):
    gbox = make_geobox(bbox, epsg)
    return gbox, os.path.join(cache_dir, grid_key(gbox, epsg))


def load_acquisitions(items, bbox, epsg, cache_dir=S1_CACHE_DIR, workers=8,
                      reporter: Reporter = SILENT):
    """Her geçiş için VV ve VH dizileri; önbellekli, geçiş geçiş indirir."""
    gbox, folder = _folder(bbox, epsg, cache_dir)
    os.makedirs(folder, exist_ok=True)
    groups: dict[str, list] = {}
    for it in items:
        groups.setdefault(acq_key(it), []).append(it)
    path = lambda k: os.path.join(folder, f"{k}.npz")
    missing = [k for k in groups if not os.path.exists(path(k))]
    reporter.info(f"{len(groups)} radar geçişi: {len(groups) - len(missing)} önbellekte, "
                  f"{len(missing)} indirilecek")
    if missing:
        from odc.stac import configure_rio, load
        configure_rio(cloud_defaults=True, GDAL_HTTP_MAX_RETRY=5, GDAL_HTTP_RETRY_DELAY=2)
        failed = 0
        for n, k in enumerate(sorted(missing), 1):
            ok = False
            for attempt in range(3):
                try:
                    ds = load(signed(groups[k]), bands=["vv", "vh"], geobox=gbox, groupby="solar_day",
                              resampling="bilinear", pool=workers)
                    sl = ds.isel(time=0)
                    np.savez_compressed(path(k), vv=sl["vv"].values.astype("float32"),
                                        vh=sl["vh"].values.astype("float32"))
                    ok = True
                    break
                except Exception:
                    time.sleep(3 * (attempt + 1))
            failed += not ok
            reporter.progress("İndiriliyor (geçiş)", n, len(missing))
        if failed:
            reporter.info(f"  {failed} geçiş indirilemedi; komutu tekrar çalıştırınca "
                          f"yalnızca onlar indirilir.")
    out = []
    for k in sorted(groups):
        if os.path.exists(path(k)):
            with np.load(path(k)) as z:
                out.append(Acquisition(k, z["vv"], z["vh"]))
    return gbox, out


def load_offline(bbox, epsg, start, end, cache_dir=S1_CACHE_DIR, reporter: Reporter = SILENT):
    gbox, folder = _folder(bbox, epsg, cache_dir)
    out = []
    for f in sorted(glob.glob(os.path.join(folder, "*.npz"))):
        k = os.path.basename(f)[:-4]
        if start <= k[:10] <= end:
            with np.load(f) as z:
                out.append(Acquisition(k, z["vv"], z["vh"]))
    reporter.info(f"Çevrimdışı: önbellekte {len(out)} radar geçişi")
    return gbox, out
