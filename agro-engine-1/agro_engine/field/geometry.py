"""Field geometry: GeoJSON reading, UTM conversion, pixel grid and field mask.
Sentinel-2 and Sentinel-1 use the same functions."""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass

import numpy as np

from ..errors import AgroError

BBOX_PAD_DEG = 0.0005   # ~50 m margin around the field


def utm_epsg(lon: float, lat: float) -> int:
    zone = int(math.floor((lon + 180) / 6) + 1)
    return (32600 if lat >= 0 else 32700) + zone


def _round_line(coords, nd=5):
    # 5 decimals ≈ 1 m: so that the ends of hand-drawn parts meet each other
    return [(round(x, nd), round(y, nd)) for x, y in coords]


def load_geojson(path: str):
    """Reads the field boundary. A polygon is used directly. If it was drawn on geojson.io with the line tool
    (one or more parts), the parts are joined and turned into a polygon."""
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
            # the parts do not form a closed ring: join them end to end in order and close
            coords = []
            for l in lines:
                coords.extend(_round_line(l.coords))
            found = [Polygon(coords)]
        geom = max(found, key=lambda g: g.area)
    else:
        geom = geoms[0] if geoms else None
    if geom is None:
        raise AgroError("GeoJSON dosyasında geometri yok.")
    if geom.geom_type not in ("Polygon", "MultiPolygon"):
        raise AgroError(f"Tarla sınırı çokgen olmalı (gelen: {geom.geom_type}). "
                        f"geojson.io'da 'Draw a polygon' aracını kullan.")
    if not geom.is_valid:
        geom = geom.buffer(0)
    return geom


def to_utm(geom_wgs, epsg):
    from pyproj import Transformer
    from shapely.ops import transform as shp_transform
    return shp_transform(Transformer.from_crs(4326, epsg, always_xy=True).transform, geom_wgs)


@dataclass(frozen=True)
class FieldGeom:
    """A field's WGS84 and UTM geometry; the bounding box for satellite searches."""
    wgs: object        # shapely geometrisi, boylam/enlem
    epsg: int

    @property
    def utm(self):
        return to_utm(self.wgs, self.epsg)

    @property
    def bbox(self) -> list[float]:
        b = self.wgs.bounds
        return [b[0] - BBOX_PAD_DEG, b[1] - BBOX_PAD_DEG, b[2] + BBOX_PAD_DEG, b[3] + BBOX_PAD_DEG]

    @property
    def centroid(self) -> tuple[float, float]:
        """(enlem, boylam)"""
        c = self.wgs.centroid
        return c.y, c.x


def build_geometry(lat=None, lon=None, radius=30.0, geojson=None) -> FieldGeom:
    """If GeoJSON is given, the field boundary; otherwise a circle of radius `radius` m around the point."""
    from pyproj import Transformer
    from shapely.geometry import Point
    from shapely.ops import transform as shp_transform

    if geojson:
        geom = load_geojson(geojson)
        c = geom.centroid
        return FieldGeom(geom, utm_epsg(c.x, c.y))
    if lat is None or lon is None:
        raise AgroError("Tarla için --geojson ya da --lat/--lon gerekli.")
    epsg = utm_epsg(lon, lat)
    fwd = Transformer.from_crs(4326, epsg, always_xy=True).transform
    inv = Transformer.from_crs(epsg, 4326, always_xy=True).transform
    circle = shp_transform(fwd, Point(lon, lat)).buffer(radius)
    return FieldGeom(shp_transform(inv, circle), epsg)


def make_geobox(bbox, epsg):
    """Exactly the same 10 m grid on every run: so the cached pixels line up on top of each other."""
    from odc.geo.geobox import GeoBox
    from pyproj import Transformer
    tr = Transformer.from_crs(4326, epsg, always_xy=True).transform
    xs, ys = zip(*(tr(x, y) for x in (bbox[0], bbox[2]) for y in (bbox[1], bbox[3])))
    b = (math.floor(min(xs) / 10) * 10, math.floor(min(ys) / 10) * 10,
         math.ceil(max(xs) / 10) * 10, math.ceil(max(ys) / 10) * 10)
    return GeoBox.from_bbox(b, crs=f"EPSG:{epsg}", resolution=10)


def grid_key(gbox, epsg) -> str:
    """Short identifier of the grid; used as the cache folder name."""
    return hashlib.sha1(f"{epsg}|{tuple(gbox.affine)[:6]}|{tuple(gbox.shape)}".encode()).hexdigest()[:12]


def field_mask(geobox, geom_utm, inset_m: float = 10.0) -> np.ndarray:
    """True = pixel inside the field. So that edge pixels (road, neighbouring field) do not mix in,
    the boundary is pulled inward by `inset_m` metres; if the field is very small, no inset is applied."""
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


def crop_window(full_mask: np.ndarray, margin: int = 3) -> tuple[int, int, int, int]:
    """A crop window (r0, r1, c0, c1) with a margin of `margin` pixels around the field."""
    rr, cc = np.where(full_mask)
    return (max(rr.min() - margin, 0), min(rr.max() + margin + 1, full_mask.shape[0]),
            max(cc.min() - margin, 0), min(cc.max() + margin + 1, full_mask.shape[1]))


def outline_px(geom_utm, affine, r0, c0):
    """Converts the field boundary to the pixel coordinates of the cropped image (for imshow)."""
    inv = ~affine
    polys = [geom_utm] if geom_utm.geom_type == "Polygon" else list(geom_utm.geoms)
    out = []
    for poly in polys:
        pts = [inv * (x, y) for x, y in poly.exterior.coords]
        out.append(([c - c0 - 0.5 for c, _ in pts], [r - r0 - 0.5 for _, r in pts]))
    return out
