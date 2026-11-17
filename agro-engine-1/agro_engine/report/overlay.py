"""Web haritası için şeffaf PNG katmanları: tarla dışı ve bulutlu pikseller saydam."""
from __future__ import annotations

import io

import numpy as np

#: Haritadaki renk ölçekleri (arayüzdeki lejant bunlarla aynı olmalı).
SCALES = {
    "ndvi": ("RdYlGn", 0.0, 1.0),
    "ndre": ("RdYlGn", 0.0, 0.8),
    "ndmi": ("BrBG", -0.3, 0.6),
    # ESA biyofiziksel: yaprak alanı (m²/m²) ve yaprak klorofili (µg/cm² yaprak)
    "lai": ("YlGn", 0.0, 6.0),
    "cab": ("RdYlGn", 15.0, 65.0),
}
#: Bir 10 m piksel kaç ekran pikseline büyütülür (tarayıcı keskin göstersin diye).
UPSCALE = 4


def index_png(arr: np.ndarray, show: np.ndarray, index: str) -> tuple[bytes, int, int]:
    """Renklendirilmiş RGBA PNG; `show` dışındaki pikseller saydam. (png, genişlik, yükseklik)"""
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
    """Medyandan gün farkı gibi işaretli değerler için (kırmızı = erken, mavi = geç)."""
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
    """Kırpılmış ızgaranın WGS84 sınırı (UTM ızgarası kuzeye hafif eğik; dört köşe ayrı ayrı)."""
    from pyproj import Transformer
    inv = Transformer.from_crs(epsg, 4326, always_xy=True).transform
    corners = [affine * (c, r) for c, r in ((c0, r0), (c1, r0), (c1, r1), (c0, r1))]
    pts = [inv(x, y) for x, y in corners]
    pts.append(pts[0])
    return "POLYGON((" + ", ".join(f"{x:.7f} {y:.7f}" for x, y in pts) + "))"
