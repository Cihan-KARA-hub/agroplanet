"""Sentinel-1 ıslaklık grafiği."""
from __future__ import annotations

from . import plt as _plt


def plot_radar(rows, classified, path, title, rain=None, known=None):
    plt = _plt()
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 7), sharex=True,
                                   gridspec_kw={"height_ratios": [3, 2]})
    for o in sorted({r.orbit for r in rows}):
        rr = [r for r in rows if r.orbit == o]
        ax1.plot([r.day for r in rr], [r.vv_anomaly for r in rr], "o-", ms=4, lw=1,
                 label=f"yörünge {o}")
    ax1.axhline(0, color="gray", lw=0.6)
    for e in classified:
        c = {"yağmur": "tab:blue", "sulama adayı": "tab:red", "sulama": "tab:green"}.get(e.kind, "tab:purple")
        ax1.plot(e.obs.day, e.obs.vv_anomaly, "*", ms=14, color=c)
    for k in known or []:
        ax1.axvline(k, color="tab:red", ls="--", lw=1)
    ax1.set_ylabel("VV sapması (dB)\nyüksek = daha ıslak")
    ax1.set_title(title + "\n★ mavi = yağmur, ★ yeşil = kayıtlı sulama, ★ kırmızı = sulama adayı, ★ mor = sebep bilinmiyor")
    ax1.legend(fontsize=8, loc="upper left")
    ax1.grid(alpha=0.3)
    if rain:
        days = sorted(rain)
        ax2.bar(days, [rain[d] for d in days], color="tab:blue", width=1)
        ax2.set_ylabel("Yağış (mm/gün)")
    ax2b = ax2.twinx()
    ax2b.plot([r.day for r in rows], [r.vh_vv_db for r in rows], "g.", ms=4)
    ax2b.set_ylabel("VH/VV (dB)\nyüksek = daha çok bitki", color="green")
    ax2.grid(alpha=0.3)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
