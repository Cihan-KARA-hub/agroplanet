"""Sentinel-2 charts: series, damage map, date maps, phenology map."""
from __future__ import annotations

import math
import os
from datetime import date

import numpy as np

from . import plt as _plt


def plot_series(obs, path: str, title: str, marks: list[date], detected=None):
    ok = [o for o in obs if o.usable]
    if not ok:
        return
    plt = _plt()
    x = [o.day for o in ok]
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.fill_between(x, [o.ndvi_p10 for o in ok], [o.ndvi_p90 for o in ok],
                    alpha=0.15, label="NDVI %10–%90 (tarla içi dağılım)")
    ax.plot(x, [o.ndvi for o in ok], "o-", label="NDVI (yeşillik)")
    ax.plot(x, [o.ndmi for o in ok], "s-", label="NDMI (su içeriği)")
    re_ok = [o for o in ok if o.ndre is not None]
    if re_ok:
        ax.plot([o.day for o in re_ok], [o.ndre for o in re_ok], "^-", color="purple",
                label="NDRE (klorofil)")
    for e in marks:
        ax.axvline(e, color="crimson", ls="--", lw=1)
        ax.text(e, 0.95, f" {e:%d.%m}", color="crimson", va="top")
    for k, ev in enumerate(detected or []):
        ax.annotate("", xy=(ev.after, ev.ndvi_after), xytext=(ev.before, ev.ndvi_before),
                    arrowprops=dict(arrowstyle="->", color="darkorange", lw=2))
        ax.text(ev.after, ev.ndvi_after - 0.06, f"{k + 1}", color="darkorange",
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


def plot_damage(before, after, mask, path: str, b_day: date, a_day: date, stats):
    plt = _plt()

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
    fig.suptitle(f"Tarlanın %{stats.frac_drop_010 * 100:.0f}'inde NDVI 0.10'dan fazla, "
                 f"%{stats.frac_drop_020 * 100:.0f}'inde 0.20'den fazla düştü (10 m piksel)")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def percentile_range(a, sel, lo=2, hi=98, min_span=0.05):
    p_lo, p_hi = np.nanpercentile(a[sel], [lo, hi])
    return float(p_lo), float(max(p_hi, p_lo + min_span))


class FieldCanvas:
    """Draws a map around the cropped surroundings of the field (boundary line, grey for cloudy pixels)."""

    def __init__(self, inside: np.ndarray, outline):
        self.inside = inside
        self.outline = outline

    def show(self, ax, arr, valid, cmap, vmin, vmax):
        inside = self.inside
        bg = np.where(inside & ~valid, 0.5, np.nan)  # cloudy pixel within the field: grey
        ax.imshow(bg, cmap="Greys", vmin=0, vmax=1, interpolation="nearest")
        im = ax.imshow(np.ma.masked_where(~(inside & valid), arr), cmap=cmap,
                       vmin=vmin, vmax=vmax, interpolation="nearest")
        for xs, ys in self.outline:
            ax.plot(xs, ys, color="black", lw=1)
        ax.set_xticks([]); ax.set_yticks([])
        ax.set_xlim(-0.5, inside.shape[1] - 0.5); ax.set_ylim(inside.shape[0] - 0.5, -0.5)
        return im


def plot_scene(canvas: FieldCanvas, d: date, nv, nr, nm, va, frac: float, relative: bool,
               haze_note: str | None, path: str):
    """NDVI, (if available) NDRE and NDMI maps side by side for one date. Returns the medians."""
    plt = _plt()
    sel = canvas.inside & va
    med_v = float(np.nanmedian(nv[sel])) if sel.any() else float("nan")
    med_m = float(np.nanmedian(nm[sel])) if sel.any() else float("nan")
    has_re = bool(np.isfinite(nr[sel]).any()) if sel.any() else False
    med_r = float(np.nanmedian(nr[sel])) if has_re else float("nan")

    def stretch(a, lo, hi):
        if not relative or not sel.any():
            return lo, hi
        return percentile_range(a, sel)

    fig, axs = plt.subplots(1, 3 if has_re else 2, figsize=(15 if has_re else 10, 5))
    im1 = canvas.show(axs[0], nv, va, "RdYlGn", *stretch(nv, 0, 1))
    axs[0].set_title(f"NDVI (yeşillik) · medyan {med_v:.2f}")
    fig.colorbar(im1, ax=axs[0], fraction=0.046)
    if has_re:
        # NDRE always relative to the date's own distribution: to show the variation within the field
        im3 = canvas.show(axs[1], nr, va, "RdYlGn", *percentile_range(nr, sel))
        axs[1].set_title(f"NDRE (klorofil) · medyan {med_r:.2f}")
        fig.colorbar(im3, ax=axs[1], fraction=0.046)
    im2 = canvas.show(axs[-1], nm, va, "BrBG", *stretch(nm, -0.3, 0.6))
    axs[-1].set_title(f"NDMI (bitkideki su) · medyan {med_m:.2f}")
    fig.colorbar(im2, ax=axs[-1], fraction=0.046)
    fig.suptitle(f"{d:%d.%m.%Y} · bulutsuz %{frac * 100:.0f} · gri = bulut/gölge"
                 + (" · renkler bu tarihe göre ölçekli" if relative else "")
                 + (f" · PUSLU ({haze_note})" if haze_note else ""))
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return med_v, med_m, (med_r if has_re else None)


def plot_summary(canvas: FieldCanvas, items, title: str, path: str, relative: bool):
    """items: list of (day, array, valid mask); all dates side by side."""
    plt = _plt()
    inside = canvas.inside
    cols = min(8, len(items))
    rows_n = math.ceil(len(items) / cols)
    h = inside.shape[0] / inside.shape[1]
    fig, axs = plt.subplots(rows_n, cols, figsize=(2.2 * cols, 2.2 * h * rows_n + 0.8),
                            squeeze=False)
    for k, ax in enumerate(axs.flat):
        if k < len(items):
            d, arr, va = items[k]
            lo, hi = percentile_range(arr, inside & va) if relative else (0, 1)
            canvas.show(ax, arr, va, "RdYlGn", lo, hi)
            ax.set_title(f"{d:%d.%m.%y}", fontsize=9)
        else:
            ax.axis("off")
    fig.suptitle(title, y=0.995)
    fig.tight_layout(rect=(0, 0, 1, 0.975))
    fig.savefig(path, dpi=110)
    plt.close(fig)


def make_gif(pngs: list[str], path: str, duration_ms: int) -> str | None:
    """Animation; if Pillow is missing, returns the error type."""
    try:
        from PIL import Image
        frames = [Image.open(p).convert("P", palette=Image.ADAPTIVE) for p in pngs]
        frames[0].save(path, save_all=True, append_images=frames[1:], duration=duration_ms, loop=0)
        return None
    except Exception as e:
        return type(e).__name__


def plot_phenology(panels, outline, mask, path: str, span_days: float):
    """panels: list of (array, title); values are the day difference from the median."""
    plt = _plt()
    fig, axs = plt.subplots(1, len(panels), figsize=(5 * len(panels), 5))
    for ax, (arr, ttl) in zip(axs, panels):
        im = ax.imshow(np.ma.masked_where(~mask | ~np.isfinite(arr), arr), cmap="RdBu",
                       vmin=-span_days, vmax=span_days, interpolation="nearest")
        for xs, ys in outline:
            ax.plot(xs, ys, color="black", lw=1)
        ax.set_title(ttl)
        ax.set_xticks([]); ax.set_yticks([])
        fig.colorbar(im, ax=ax, fraction=0.046, label="medyandan fark, gün")
    fig.suptitle("Kırmızı = erken (yeşerme/sararma) ya da kısa; mavi = geç ya da uzun")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def write_geotiff(path, layers: list[tuple[np.ndarray, str]], affine, epsg):
    import rasterio
    h, w = layers[0][0].shape
    with rasterio.open(path, "w", driver="GTiff", height=h, width=w, count=len(layers),
                       dtype="float32", crs=f"EPSG:{epsg}", transform=affine,
                       nodata=np.nan) as dst:
        for k, (arr, name) in enumerate(layers, 1):
            dst.write(arr.astype("float32"), k)
            dst.set_band_description(k, name)
