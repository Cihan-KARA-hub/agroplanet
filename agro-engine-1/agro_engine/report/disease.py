"""Hastalık riski şeridi."""
from __future__ import annotations

from . import plt as _plt


def plot_disease(res, path, title, ndvi_obs=None, flowering=None):
    plt = _plt()
    from matplotlib.patches import Patch

    colors = {"yüksek": "#c0392b", "orta": "#f0a500", "düşük": "#e8eef2"}
    names = [r.disease.name for r in res.values()]
    fig, ax = plt.subplots(figsize=(12, 1.2 + 0.7 * len(res)))
    for row, r in enumerate(res.values()):
        for d, lv in r.levels.items():
            ax.barh(row, 1, left=d, height=0.7, color=colors[lv], linewidth=0)
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels(names)
    ax.invert_yaxis()
    if flowering:
        ax.axvspan(flowering[0], flowering[1], color="gray", alpha=0.12)
        ax.text(flowering[0], -0.6, " çiçeklenme (tahmini)", fontsize=9, color="dimgray")
    if ndvi_obs:
        ax2 = ax.twinx()
        ax2.plot([d for d, _ in ndvi_obs], [v for _, v in ndvi_obs], "k.-", lw=1, alpha=0.6)
        ax2.set_ylim(0, 1.05)
        ax2.set_ylabel("NDVI")
    ax.legend(handles=[Patch(color=colors["yüksek"], label="yüksek risk"),
                       Patch(color=colors["orta"], label="orta risk")],
              loc="lower right", fontsize=9)
    ax.set_title(title)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
