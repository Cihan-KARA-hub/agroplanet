"""Transparent PNG layers for the web map: pixels outside the field and cloudy pixels are transparent."""
from __future__ import annotations

import io

import numpy as np

#: Colour scales on the map (the legend in the UI must be the same as these).
SCALES = {
    "ndvi": ("RdYlGn", 0.0, 1.0),
    "ndre": ("RdYlGn", 0.0, 0.8),
    "ndmi": ("BrBG", -0.3, 0.6),
    # ESA biophysical: leaf area (m²/m²) and leaf chlorophyll (µg/cm² leaf)
    "lai": ("YlGn", 0.0, 6.0),
    "cab": ("RdYlGn", 15.0, 65.0),
}
#: How many screen pixels a 10 m pixel is enlarged to (so that the browser shows it sharp).
UPSCALE = 4


def index_png(arr: np.ndarray, show: np.ndarray, index: str) -> tuple[bytes, int, int]:
    """Coloured RGBA PNG; pixels other than `show` are transparent. (png, width, height)"""
    from matplotlib import colormaps
    from PIL import Image

    cmap_name, vmin, vmax = SCALES[index]
    norm = np.clip((arr - vmin) / (vmax - vmin), 0, 1)
    rgba = (colormaps[cmap_name](np.nan_to_num(norm)) * 255).astype("uint8")
    rgba[..., 3] = np.where(show & np.isfinite(arr), 230, 0)
    img = Image.fromarray(rgba, "RGBA").resize(
        (arr.shape[1] * UPSCALE, arr.shape[0] * UPSCALE), Image.NEAREST)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue(), img.width, img.height


def diverging_png(arr: np.ndarray, show: np.ndarray, span: float) -> tuple[bytes, int, int]:
    """For signed values such as the day difference from the median (red = early, blue = late)."""
    from matplotlib import colormaps
    from PIL import Image

    norm = np.clip((arr + span) / (2 * span), 0, 1)
    rgba = (colormaps["RdBu"](np.nan_to_num(norm, nan=0.5)) * 255).astype("uint8")
    rgba[..., 3] = np.where(show & np.isfinite(arr), 230, 0)
    img = Image.fromarray(rgba, "RGBA").resize(
        (arr.shape[1] * UPSCALE, arr.shape[0] * UPSCALE), Image.NEAREST)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue(), img.width, img.height


def crop_bounds_wkt(affine, r0: int, r1: int, c0: int, c1: int, epsg: int) -> str:
    """WGS84 bounds of the cropped grid (the UTM grid tilts slightly north; the four corners are separate)."""
    from pyproj import Transformer
    inv = Transformer.from_crs(epsg, 4326, always_xy=True).transform
    corners = [affine * (c, r) for c, r in ((c0, r0), (c1, r0), (c1, r1), (c0, r1))]
    pts = [inv(x, y) for x, y in corners]
    pts.append(pts[0])
    return "POLYGON((" + ", ".join(f"{x:.7f} {y:.7f}" for x, y in pts) + "))"
