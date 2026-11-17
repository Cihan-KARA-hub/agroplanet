"""Bir tarla için uydu verisini hazırlar: arama, önbellek, tarla maskesi."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..config import FIELD_INSET_M, MAX_CLOUD, S2_CACHE_DIR
from ..errors import AgroError
from ..field.geometry import FieldGeom, field_mask
from ..reporting import SILENT, Reporter
from . import cache, stac


@dataclass
class FieldScene:
    geom: FieldGeom
    cube: cache.Cube
    mask: np.ndarray          # tarla içi (kenardan içeri çekilmiş) pikseller

    @property
    def pixels(self) -> int:
        return int(self.mask.sum())


def load_field_scene(geom: FieldGeom, start: str, end: str, *, offline: bool = False,
                     max_cloud: float = MAX_CLOUD, workers: int = 8,
                     inset_m: float = FIELD_INSET_M, cache_dir: str = S2_CACHE_DIR,
                     reporter: Reporter = SILENT) -> FieldScene:
    if offline:
        cube = cache.load_cube_offline(geom.bbox, geom.epsg, start, end, cache_dir, reporter)
    else:
        reporter.info(f"Arama: {start} → {end}, EPSG:{geom.epsg}")
        items = stac.search_items(geom.bbox, start, end, max_cloud)
        reporter.info(f"{len(items)} sahne bulundu")
        if not items:
            raise AgroError("Bu tarih aralığında sahne yok.")
        cube = cache.load_cube(items, geom.bbox, geom.epsg, cache_dir, workers, reporter)
    if not cube.days:
        raise AgroError("Hiç görüntü indirilemedi; internet bağlantısını kontrol edip tekrar çalıştır.")
    mask = field_mask(cube.geobox, geom.utm, inset_m)
    reporter.info(f"Tarla içinde {int(mask.sum())} piksel (10 m x 10 m)")
    if mask.sum() == 0:
        raise AgroError("Tarla çok küçük ya da geometri hatalı.")
    return FieldScene(geom, cube, mask)
