"""File reading/writing (CSV). The computation modules know nothing about files; the command line uses this.
The CSV column names are Turkish, because farmers open these files too."""
from __future__ import annotations

import csv
import os
from datetime import date, datetime

from .config import EFFICIENCY


def _open_w(path):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    return open(path, "w", newline="", encoding="utf-8")


def _blank(x):
    return "" if x is None else x


# ---------------------------------------------------------------- irrigation and weather
def load_irrigations(path: str | None, method: str) -> dict[date, float]:
    """sulamalar.csv (tarih,mm: gross water applied to the field) -> NET mm per day."""
    if not path:
        return {}
    out: dict[date, float] = {}
    with open(path, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            d = date.fromisoformat(row["tarih"].strip())
            out[d] = out.get(d, 0.0) + float(row["mm"]) * EFFICIENCY[method]
    return out


def load_irrigation_dates(path: str) -> list[date]:
    with open(path, encoding="utf-8-sig") as f:
        return sorted(date.fromisoformat(r["tarih"].strip()) for r in csv.DictReader(f))


def load_weather_csv(path: str) -> list[tuple[date, float, float]]:
    """tarih,et0,yagis"""
    with open(path, encoding="utf-8-sig") as f:
        return [(date.fromisoformat(r["tarih"]), float(r["et0"]), float(r["yagis"]))
                for r in csv.DictReader(f)]


def load_hourly_csv(path):
    """zaman,sicaklik,nem,yagis"""
    from .disease.rules import Hour
    with open(path, encoding="utf-8-sig") as f:
        return [Hour(datetime.fromisoformat(r["zaman"]), float(r["sicaklik"]),
                     float(r["nem"]), float(r["yagis"])) for r in csv.DictReader(f)]


def write_backtest_csv(path, actual, model, kc_sat):
    with _open_w(path) as f:
        w = csv.writer(f)
        w.writerow(["tarih", "dap", "kc", "zr_m", "et0", "etc", "yagis_etkili",
                    "sulama_gercek", "dr_gercek", "raw", "taw", "ks_gercek",
                    "sulama_model", "dr_model", "ks_model", "kc_kaynak"])
        for a, m in zip(actual.history, model.history):
            w.writerow([a.day, a.dap, f"{a.kc:.2f}", f"{a.zr:.2f}", f"{a.et0:.2f}",
                        f"{a.etc:.2f}", f"{a.p_eff:.1f}", f"{a.irrigation:.1f}",
                        f"{a.dr:.1f}", f"{a.raw:.1f}", f"{a.taw:.1f}", f"{a.ks:.2f}",
                        f"{m.irrigation:.1f}", f"{m.dr:.1f}", f"{m.ks:.2f}",
                        "uydu" if kc_sat and a.day in kc_sat else "tablo"])


# ---------------------------------------------------------------- uydu serisi
SERIES_COLUMNS = ["tarih", "gecerli_oran", "ndvi", "ndmi", "ndvi_p10", "ndvi_p90",
                  "ndre", "ndre_p10", "ndre_p90", "mavi", "aot", "puslu", "not"]


def write_series_csv(path, obs) -> None:
    with _open_w(path) as f:
        w = csv.writer(f)
        w.writerow(SERIES_COLUMNS)
        for o in obs:
            w.writerow([o.day.isoformat(), o.valid_frac, _blank(o.ndvi), _blank(o.ndmi),
                        _blank(o.ndvi_p10), _blank(o.ndvi_p90), _blank(o.ndre),
                        _blank(o.ndre_p10), _blank(o.ndre_p90), _blank(o.blue),
                        _blank(o.aot), int(o.hazy), o.note])


def load_ndvi_csv(path: str) -> list[tuple[date, float]]:
    """(date, ndvi) pairs from the satellite series CSV; empty ndvi is skipped."""
    out = []
    with open(path, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            v = (row.get("ndvi") or "").strip()
            if v and v.lower() != "nan":
                out.append((date.fromisoformat(row["tarih"].strip()), float(v)))
    out.sort()
    return out


def write_image_index_csv(path, rows: list[dict]) -> None:
    with _open_w(path) as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def write_phenology_csv(path, summary, fmt_date) -> None:
    from .optical.phenology import PHASES
    with _open_w(path) as f:
        w = csv.writer(f)
        w.writerow(["olcu", "deger"])
        for k, name in enumerate(PHASES):
            w.writerow([f"{name}_medyan", fmt_date(summary.medians[k])])
        if summary.early_frac is not None:
            w.writerow(["sararma_erken_oran", round(summary.early_frac, 3)])
            w.writerow(["sararma_gec_oran", round(summary.late_frac, 3)])
            w.writerow(["sararma_p10_gun", round(summary.sen_p10_days, 1)])
            w.writerow(["sararma_p90_gun", round(summary.sen_p90_days, 1)])
        if summary.green_median_days is not None:
            w.writerow(["yesil_sure_medyan_gun", round(summary.green_median_days, 1)])


# ---------------------------------------------------------------- radar
def write_radar_csv(path, rows, rain) -> None:
    with _open_w(path) as f:
        w = csv.writer(f)
        w.writerow(["zaman", "yorunge", "vv_db", "vh_db", "vh_vv_db", "vv_anomali", "piksel",
                    "yagis_mm"])
        for r in rows:
            w.writerow([r.time.isoformat(), r.orbit, f"{r.vv_db:.2f}", f"{r.vh_db:.2f}",
                        f"{r.vh_vv_db:.2f}", f"{r.vv_anomaly:.2f}", r.pixels,
                        f"{rain.get(r.day, 0):.1f}" if rain else ""])


# ---------------------------------------------------------------- disease
def write_disease_csv(path, res) -> None:
    with _open_w(path) as f:
        w = csv.writer(f)
        keys = list(res)
        w.writerow(["tarih"] + [f"{k}_uygun" for k in keys] + [f"{k}_risk" for k in keys])
        for d in sorted(next(iter(res.values())).levels):
            w.writerow([d] + [int(res[k].favourable[d]) for k in keys]
                       + [res[k].levels[d] for k in keys])
