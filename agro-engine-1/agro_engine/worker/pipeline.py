"""Processes a field end to end: weather → satellite → radar → season analyses. Each step in a separate process;
the failure of one step does not stop the others (the field is marked "partial")."""
from __future__ import annotations

import traceback
from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np

from ..config import EFFICIENCY
from ..core.soils import SOILS
from ..core.water_balance import DayInput, Field, WaterBalance
from ..field.geometry import crop_window, field_mask
from ..optical.cache import Cube
from ..optical.events import detect_drops
from ..optical.indices import scene_indices
from ..optical.phenology import ordinal_to_date, phenology_maps, summarise as pheno_summary
from ..optical.series import hazy_days, time_series
from ..radar.series import add_anomalies, classify, detect_wet, field_series
from ..reporting import SILENT, Reporter
from .assets import AssetStore
from .model import FieldTarget, SeasonTarget
from .repository import EngineRepository
from .sources import Sources

DEFAULT_SOIL = "tin"
DISEASE_CROPS = ("bugday", "arpa")
LEVEL_CODES = {"yüksek": "yuksek", "orta": "orta", "düşük": "dusuk"}
WET_SUBTYPES = {"yağmur": "yagmur", "sulama": "sulama", "sulama adayı": "sulama_adayi", "ıslanma": "islanma"}


@dataclass
class FieldResult:
    steps: dict[str, str] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        if not self.errors:
            return "ok"
        return "failed" if all(v != "ok" for v in self.steps.values()) else "partial"


class FieldPipeline:
    def __init__(self, repo: EngineRepository, sources: Sources, assets: AssetStore,
                 today: date, reporter: Reporter = SILENT, skip: set[str] = frozenset()):
        self.repo = repo
        self.sources = sources
        self.assets = assets
        self.today = today
        self.rep = reporter
        self.skip = skip

    # ------------------------------------------------------------------ entry
    def run(self, f: FieldTarget) -> FieldResult:
        res = FieldResult()
        start, end = f.window(self.today)
        self.rep.info(f"\n== {f.name} (#{f.id}) {start} → {end}, {len(f.seasons)} sezon")
        ctx = _Context(f, start, end)
        self._step(res, "hava", lambda: self._weather(ctx))
        self._step(res, "uydu", lambda: self._optical(ctx))
        self._step(res, "radar", lambda: self._radar(ctx))
        for s in f.seasons:
            self._step(res, f"sezon {s.id}", lambda s=s: self._season(ctx, s))
        self.repo.update_sync(f.id, ctx.optical_until, ctx.radar_until, ctx.weather_until)
        self.repo.commit()
        return res

    def _step(self, res: FieldResult, name: str, fn) -> None:
        if name in self.skip:
            res.steps[name] = "atlandı"
            return
        try:
            note = fn()
            self.repo.commit()
            res.steps[name] = "ok"
            self.rep.info(f"  {name}: ok" + (f" ({note})" if note else ""))
        except Exception as e:  # the failure of one step does not stop the field's other steps
            self.repo.rollback()
            res.steps[name] = "hata"
            res.errors.append(f"{name}: {type(e).__name__}: {e}")
            self.rep.info(f"  {name}: HATA {type(e).__name__}: {e}")
            self.rep.info(traceback.format_exc(limit=3))

    # ------------------------------------------------------------------ hava
    def _weather(self, ctx: "_Context") -> str:
        lat, lon = ctx.field.geom.centroid
        observed, forecast = self.sources.weather(lat, lon, ctx.start, ctx.end, self.today)
        self.repo.upsert_weather(ctx.field.id, observed)
        if forecast:
            self.repo.upsert_forecast(ctx.field.id, self.today, forecast)
        ctx.forecast = forecast
        ctx.weather_until = observed[-1].day if observed else None
        return f"{len(observed)} gün, {len(forecast)} gün tahmin"

    # ------------------------------------------------------------------ Sentinel-2
    def _optical(self, ctx: "_Context") -> str:
        f = ctx.field
        scene = self.sources.optical(f.geom, ctx.start, ctx.end)
        obs = time_series(scene.cube, scene.mask, latlon=f.geom.centroid)
        self.repo.upsert_optical(f.id, obs)
        ctx.scene, ctx.obs = scene, obs
        usable = [o for o in obs if o.usable]
        ctx.optical_until = max((o.day for o in obs), default=None)

        drops = detect_drops(obs)
        rows = []
        for e in drops:
            s = f.season_on(e.after)
            rows.append((s.id if s else None, e.kind.value, e.before, e.after, round(e.drop, 4), e.patchy,
                         {"ndvi_once": e.ndvi_before, "ndvi_sonra": e.ndvi_after}))
        self.repo.replace_detections(f.id, "ndvi_drop", ctx.start, ctx.end, rows)
        n_img = self._scene_assets(ctx)
        return f"{len(usable)}/{len(obs)} tarih kullanılabilir, {len(drops)} düşüş, {n_img} görsel"

    def _scene_assets(self, ctx: "_Context") -> int:
        from ..report.overlay import crop_bounds_wkt, index_png
        f, cube = ctx.field, ctx.scene.cube
        full = field_mask(cube.geobox, f.geom.utm, 0)
        r0, r1, c0, c1 = crop_window(full, margin=1)
        inside = full[r0:r1, c0:c1]
        bounds = crop_bounds_wkt(cube.geobox.affine, r0, r1, c0, c1, f.geom.epsg)
        usable = {o.day for o in ctx.obs if o.usable}
        n = 0
        for i, day in enumerate(cube.days):
            if day not in usable:
                continue
            ix = scene_indices(cube.bands(i), cube.offset(i))
            valid = ix.valid[r0:r1, c0:c1] & inside
            layers = [("ndvi", ix.ndvi), ("ndre", ix.ndre), ("ndmi", ix.ndmi)]
            bp = self._biophysics(cube, i, full, f)
            if bp is not None:
                from ..config import BIOPHYS_LAI_MIN
                layers += [("lai", bp.lai), ("cab", bp.leaf_chlorophyll(BIOPHYS_LAI_MIN))]
            for index, arr in layers:
                crop = arr[r0:r1, c0:c1]
                if not np.isfinite(crop[valid]).any():
                    continue
                png, w, h = index_png(crop, valid, index)
                key = f"fields/{f.id}/{index}/{day.isoformat()}.png"
                self.assets.put(key, png, "image/png")
                # Dated maps are not tied to a season (a single file whichever season that day falls in);
                # the analysis endpoint selects them by day.
                self.repo.upsert_asset(f.id, None, day, f"{index}_map", "png", key, bounds, w, h)
                n += 1
        return n

    @staticmethod
    def _biophysics(cube, i, mask, f):
        """Pixel-by-pixel biophysical values for the map (None if there are no extra bands)."""
        from ..optical.angles import for_cached_day
        from ..optical.biophys import INPUT_BANDS, compute
        from ..optical.indices import reflectance
        bands, off, meta = cube.bands(i), cube.offset(i), cube.day_meta(i)
        if not all(b in bands for b in INPUT_BANDS):
            return None
        angles = meta.angles or for_cached_day(cube.days[i], *f.geom.centroid)
        refl = {b: reflectance(bands[b], off) for b in INPUT_BANDS}
        return compute(refl, angles, mask, meta.platform)

    # ------------------------------------------------------------------ Sentinel-1
    def _radar(self, ctx: "_Context") -> str:
        f = ctx.field
        mask, acqs = self.sources.radar(f.geom, ctx.start, ctx.end)
        rows = add_anomalies(field_series(acqs, mask))
        self.repo.upsert_radar(f.id, rows)
        ctx.radar_until = rows[-1].day if rows else None
        rain = {d: p for d, _, p in self.repo.weather_between(f.id, ctx.start - timedelta(days=5), ctx.end)}
        irrigated = {r.day for s in f.seasons for r in s.irrigations}
        events = classify(detect_wet(rows), rain or None, irrigation_days=irrigated)
        det = []
        for e in events:
            s = f.season_on(e.obs.day)
            det.append((s.id if s else None, WET_SUBTYPES[e.kind], e.obs.day, e.obs.day,
                        round(e.obs.vv_anomaly, 2), None,
                        {"yorunge": e.obs.orbit, "yagis_mm": e.rain_mm}))
        # wetting can be seen in two orbits on the same day: the strongest per day
        best = {}
        for row in det:
            if row[2] not in best or row[4] > best[row[2]][4]:
                best[row[2]] = row
        self.repo.replace_detections(f.id, "wet", ctx.start, ctx.end, list(best.values()))
        return f"{len(rows)} geçiş, {len(best)} ıslanma"

    # ------------------------------------------------------------------ sezon
    def _season(self, ctx: "_Context", s: SeasonTarget) -> str:
        notes = [s.date_warning] if s.date_warning else []
        notes.append(self._water_balance(ctx, s))
        if s.crop_code in DISEASE_CROPS and "hastalik" not in self.skip:
            notes.append(self._disease(ctx, s))
        notes.append(self._phenology(ctx, s))
        notes.append(self._assessment(ctx, s))
        return "; ".join(n for n in notes if n)

    def _assessment(self, ctx: "_Context", s: SeasonTarget) -> str:
        """Leaf (decline / yellowing) and water (satellite + FAO-56) assessment."""
        from ..analysis.assessment import assess_season
        if not ctx.obs:
            return ""
        rows = assess_season(ctx.obs, ctx.ks.get(s.id, {}), s.crop, s.planting, s.end,
                             ctx.senescence.get(s.id))
        self.repo.replace_assessment(s.id, rows)
        done = [a for a in rows if not a.skipped]
        if not done:
            return "değerlendirme: biyofiziksel veri yok" if all(a.skipped == "biyofizik_yok" for a in rows) \
                else f"değerlendirme: {len(rows)} gün, hepsi değerlendirme dışı"
        flags = sum(1 for a in done if a.water in ("su_stresi", "kontrol") or a.canopy in ("sararma", "yaprak_kaybi"))
        return f"değerlendirme: {len(done)} gün, {flags} uyarı"

    def _water_balance(self, ctx: "_Context", s: SeasonTarget) -> str:
        from ..analysis.ndvi_kc import forecast_kcb, kcb_series
        from ..config import WETTED_FRACTION
        from ..core.recommend import recommend
        from ..core.water_balance import climate_adjusted
        from ..core.yield_response import yield_ratio

        f = ctx.field
        last = min(s.end, self.today)
        weather = self.repo.weather_days(f.id, s.planting, last)
        if not weather:
            return "hava verisi yok, su dengesi atlandı"
        method = f.irrigation_method if f.irrigation_method in EFFICIENCY else None
        irr: dict[date, float] = {}
        fw: dict[date, float] = {}
        for r in s.irrigations:
            m = r.method or method or "salma"
            irr[r.day] = irr.get(r.day, 0.0) + r.gross_mm * EFFICIENCY[m]
            fw[r.day] = max(fw.get(r.day, 0.0), WETTED_FRACTION[m])
        days = [DayInput(d, e, p, irr.get(d, 0.0), None, u2, rh, fw.get(d)) for d, e, p, u2, rh in weather]

        # FAO-56 Eq. 70: Kcb_mid/Kcb_end according to this season's wind and humidity; the satellite Kcb is scaled accordingly.
        crop = climate_adjusted(s.crop, s.planting, days)
        obs = [(o.day, o.ndvi) for o in ctx.obs if o.usable] if ctx.obs else []
        kcb_sat = kcb_series(obs, crop, s.planting, s.end) if obs else {}
        for d in days:
            d.kcb_override = kcb_sat.get(d.day)

        model = Field(crop, SOILS[f.soil or DEFAULT_SOIL], s.planting,
                      irrigation_fw=WETTED_FRACTION.get(method or "salma", 1.0))
        wb = WaterBalance(model)
        wb.run(days)
        self.repo.replace_water_balance(s.id, wb.history, lambda d: "uydu" if d in kcb_sat else "tablo")
        ctx.yield_ratio[s.id] = yield_ratio(wb.history, crop)
        ctx.ks[s.id] = {h.day: h.ks for h in wb.history if h.in_season}
        stressed = sum(1 for h in wb.history if h.ks < 1 and h.in_season)
        note = f"su dengesi {len(wb.history)} gün, {stressed} stresli gün"

        if s.is_open and method and wb.history and self.today <= s.end:
            today = wb.history[-1]
            future = [w for w in ctx.forecast if w.day > today.day]
            kcb_fc = forecast_kcb(crop, s.planting, today.day, today.kcb, [w.day for w in future])
            fc = [DayInput(w.day, w.et0, w.precip, 0.0, kcb_fc[w.day], w.u2, w.rh_min) for w in future]
            if not fc:
                note += ", tahmin yok: öneri yalnızca bugüne göre"
            rec = recommend(wb, fc, method)
            self.repo.upsert_recommendation(s.id, self.today, rec)
            note += f", öneri: {rec.action}"
        return note

    def _disease(self, ctx: "_Context", s: SeasonTarget) -> str:
        from ..disease.rules import analyse, flowering_from_ndvi
        f = ctx.field
        start = max(s.planting, date(s.end.year, 3, 1))
        last = min(s.end, self.today - timedelta(days=1))
        if start > last:
            return ""
        lat, lon = f.geom.centroid
        hours = self.sources.hourly(lat, lon, start, last, self.today)
        obs = [(o.day, o.ndvi) for o in (ctx.obs or []) if o.usable and start <= o.day <= last]
        flowering = flowering_from_ndvi(obs) if obs else None
        res = analyse(hours, s.crop_code, flowering)
        rows = [(key, d, bool(r.favourable[d]), LEVEL_CODES[lv])
                for key, r in res.items() for d, lv in r.levels.items()]
        self.repo.replace_disease(s.id, rows)
        ctx.flowering[s.id] = flowering
        high = sum(len(r.periods) for r in res.values())
        return f"hastalık: {high} yüksek riskli dönem"

    def _phenology(self, ctx: "_Context", s: SeasonTarget) -> str:
        from ..report.overlay import crop_bounds_wkt, diverging_png
        f = ctx.field
        summary = {"yield_ratio": ctx.yield_ratio.get(s.id)}
        fl = ctx.flowering.get(s.id)
        if fl:
            summary["flowering_from"], summary["flowering_to"] = fl
        note = ""
        if ctx.scene is not None:
            w0, w1 = s.window(self.today)
            cube = ctx.scene.cube
            keep = [d for d in cube.days if w0 <= d <= w1]
            sub = Cube(cube.geobox, keep, cube.arrays, cube.offsets)
            hazy = hazy_days([o for o in ctx.obs if w0 <= o.day <= w1])
            mask = ctx.scene.mask
            ph = phenology_maps(sub, mask, hazy)
            ps = pheno_summary(ph, mask)
            up, pk, sen = (ordinal_to_date(x) for x in ps.medians)
            summary.update(green_up=up, peak=pk, senescence=sen, green_days=ps.green_median_days,
                           senescence_early_frac=ps.early_frac)
            ctx.senescence[s.id] = sen
            if sen:
                full = field_mask(cube.geobox, f.geom.utm, 0)
                r0, r1, c0, c1 = crop_window(full, margin=1)
                dev = (ph[2] - ps.medians[2])[r0:r1, c0:c1]
                png, w, h = diverging_png(dev, mask[r0:r1, c0:c1], span=15)
                key = f"fields/{f.id}/seasons/{s.id}/sararma.png"
                self.assets.put(key, png, "image/png")
                self.repo.upsert_asset(f.id, s.id, None, "phenology_map", "png", key,
                                       crop_bounds_wkt(cube.geobox.affine, r0, r1, c0, c1, f.geom.epsg), w, h)
            note = f"sararma {sen}" if sen else "fenoloji: yeterli gözlem yok"
        self.repo.upsert_summary(s.id, **summary)
        return note


@dataclass
class _Context:
    """Intermediate results shared between steps while a field is processed."""
    field: FieldTarget
    start: date
    end: date
    scene: object = None
    obs: list = None
    forecast: list = field(default_factory=list)
    optical_until: date | None = None
    radar_until: date | None = None
    weather_until: date | None = None
    yield_ratio: dict = field(default_factory=dict)
    flowering: dict = field(default_factory=dict)
    ks: dict = field(default_factory=dict)            # season → {day: FAO-56 Ks}
    senescence: dict = field(default_factory=dict)    # sezon → sararma tarihi
