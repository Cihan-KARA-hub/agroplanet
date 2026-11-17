"""Database access: reads from the app schema, writes to the engine schema (with the agro_engine role).

All writes are upserts on the natural key; reprocessing a season updates the rows.
A season's "list" results (events, disease risk) are deleted and rewritten for the season,
so that a detection that disappears with new data does not hang around in the database.
"""
from __future__ import annotations

import json
from datetime import date

from ..field.geometry import FieldGeom, utm_epsg
from .model import FieldTarget, IrrigationRecord, SeasonTarget


class EngineRepository:
    def __init__(self, conn, engine_version: str):
        self.conn = conn
        self.version = engine_version

    # ------------------------------------------------------------------ okuma
    def load_targets(self, field_id: int | None = None) -> list[FieldTarget]:
        from shapely.geometry import shape

        with self.conn.cursor() as cur:
            cur.execute("""
                SELECT id, name, ST_AsGeoJSON(geom), soil_texture, irrigation_method
                  FROM app.field
                 WHERE archived_at IS NULL AND (%(fid)s::bigint IS NULL OR id = %(fid)s)
                 ORDER BY id""", {"fid": field_id})
            fields = []
            for fid, name, gj, soil, method in cur.fetchall():
                g = shape(json.loads(gj))
                c = g.centroid
                fields.append(FieldTarget(fid, name, FieldGeom(g, utm_epsg(c.x, c.y)), soil, method))
            by_id = {f.id: f for f in fields}
            if not by_id:
                return []
            cur.execute("""
                SELECT id, field_id, crop, planting_date, expected_end, harvest_date, stage_days
                  FROM app.season WHERE field_id = ANY(%s) ORDER BY planting_date""", (list(by_id),))
            seasons = {}
            for sid, fid, crop, pl, exp, hv, stages in cur.fetchall():
                s = SeasonTarget(sid, crop, pl, exp, hv, list(stages) if stages else None)
                seasons[sid] = s
                by_id[fid].seasons.append(s)
            if seasons:
                cur.execute("""
                    SELECT season_id, day, gross_mm, method FROM app.irrigation
                     WHERE season_id = ANY(%s) ORDER BY day""", (list(seasons),))
                for sid, day, mm, method in cur.fetchall():
                    seasons[sid].irrigations.append(IrrigationRecord(day, float(mm), method))
        return fields

    # ------------------------------------------------------------------ run record
    def start_run(self) -> int:
        with self.conn.cursor() as cur:
            cur.execute("INSERT INTO engine.run(status, engine_version) VALUES ('running', %s) RETURNING id",
                        (self.version,))
            run_id = cur.fetchone()[0]
        self.conn.commit()
        return run_id

    def finish_run(self, run_id: int, status: str) -> None:
        with self.conn.cursor() as cur:
            cur.execute("UPDATE engine.run SET status = %s, finished_at = now() WHERE id = %s", (status, run_id))
        self.conn.commit()

    def record_field(self, run_id: int, field_id: int, status: str, steps: dict, error: str | None) -> None:
        with self.conn.cursor() as cur:
            cur.execute("""
                INSERT INTO engine.run_field(run_id, field_id, status, steps, error, finished_at)
                VALUES (%s, %s, %s, %s, %s, now())
                ON CONFLICT (run_id, field_id) DO UPDATE
                   SET status = EXCLUDED.status, steps = EXCLUDED.steps, error = EXCLUDED.error,
                       finished_at = now()""", (run_id, field_id, status, json.dumps(steps), error))
        self.conn.commit()

    def update_sync(self, field_id: int, optical_until: date | None, radar_until: date | None,
                    weather_until: date | None) -> None:
        with self.conn.cursor() as cur:
            cur.execute("""
                INSERT INTO engine.sync_state(field_id, optical_until, radar_until, weather_until, backfilled_at)
                VALUES (%s, %s, %s, %s, now())
                ON CONFLICT (field_id) DO UPDATE
                   SET optical_until = coalesce(EXCLUDED.optical_until, engine.sync_state.optical_until),
                       radar_until = coalesce(EXCLUDED.radar_until, engine.sync_state.radar_until),
                       weather_until = coalesce(EXCLUDED.weather_until, engine.sync_state.weather_until),
                       updated_at = now()""", (field_id, optical_until, radar_until, weather_until))

    # ------------------------------------------------------------------ hava
    def upsert_weather(self, field_id: int, days) -> None:
        self._many("""
            INSERT INTO engine.weather_daily(field_id, day, tmin_c, tmax_c, precip_mm, et0_mm, rs_mj, u2_ms, rh_min)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (field_id, day) DO UPDATE
               SET tmin_c = EXCLUDED.tmin_c, tmax_c = EXCLUDED.tmax_c, precip_mm = EXCLUDED.precip_mm,
                   et0_mm = EXCLUDED.et0_mm, rs_mj = EXCLUDED.rs_mj,
                   u2_ms = coalesce(EXCLUDED.u2_ms, engine.weather_daily.u2_ms),
                   rh_min = coalesce(EXCLUDED.rh_min, engine.weather_daily.rh_min), fetched_at = now()""",
            [(field_id, w.day, w.tmin, w.tmax, w.precip, w.et0, w.rs, w.u2, w.rh_min) for w in days])

    def upsert_forecast(self, field_id: int, issued_on: date, days) -> None:
        self._many("""
            INSERT INTO engine.forecast_daily(field_id, issued_on, day, tmin_c, tmax_c, precip_mm, et0_mm, rs_mj,
                                              u2_ms, rh_min)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (field_id, issued_on, day) DO UPDATE
               SET tmin_c = EXCLUDED.tmin_c, tmax_c = EXCLUDED.tmax_c, precip_mm = EXCLUDED.precip_mm,
                   et0_mm = EXCLUDED.et0_mm, rs_mj = EXCLUDED.rs_mj, u2_ms = EXCLUDED.u2_ms,
                   rh_min = EXCLUDED.rh_min, fetched_at = now()""",
            [(field_id, issued_on, w.day, w.tmin, w.tmax, w.precip, w.et0, w.rs, w.u2, w.rh_min) for w in days])

    def weather_between(self, field_id: int, start: date, end: date) -> list[tuple[date, float, float]]:
        """(day, et0, rain): for radar classification."""
        return [(d, e, p) for d, e, p, _, _ in self.weather_days(field_id, start, end)]

    def weather_days(self, field_id: int, start: date, end: date) -> list[tuple]:
        """(day, et0, rain, u2, RHmin): for the water balance (climate data may be empty in old records)."""
        with self.conn.cursor() as cur:
            cur.execute("""SELECT day, et0_mm, precip_mm, u2_ms, rh_min FROM engine.weather_daily
                            WHERE field_id = %s AND day BETWEEN %s AND %s ORDER BY day""",
                        (field_id, start, end))
            return [(d, float(e), float(p), _f(u), _f(rh)) for d, e, p, u, rh in cur.fetchall()]

    # ------------------------------------------------------------------ satellite and radar
    OPTICAL_COLUMNS = ("valid_frac", "ndvi", "ndmi", "ndvi_p10", "ndvi_p90", "ndre", "ndre_p10", "ndre_p90",
                       "blue", "aot", "hazy", "note", "lai", "lai_p10", "lai_p90", "ccc", "cwc", "fcover",
                       "fapar", "cab", "cw", "bio_domain", "bio_low_confidence", "angles_approx", "ndyi")

    def upsert_optical(self, field_id: int, obs) -> None:
        cols = self.OPTICAL_COLUMNS
        sets = ", ".join(f"{c} = EXCLUDED.{c}" for c in cols)
        self._many(f"""
            INSERT INTO engine.optical_obs(field_id, day, {", ".join(cols)}, engine_version)
            VALUES (%s, %s, {", ".join(["%s"] * len(cols))}, %s)
            ON CONFLICT (field_id, day) DO UPDATE
               SET {sets}, engine_version = EXCLUDED.engine_version, computed_at = now()""",
            [(field_id, o.day, *[(getattr(o, c) or None) if c == "note" else getattr(o, c) for c in cols],
              self.version) for o in obs])

    def upsert_radar(self, field_id: int, rows) -> None:
        self._many("""
            INSERT INTO engine.radar_obs(field_id, day, orbit, vv_db, vh_db, vh_vv_db, vv_anomaly_db,
                                         pixels, engine_version)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (field_id, day, orbit) DO UPDATE
               SET vv_db = EXCLUDED.vv_db, vh_db = EXCLUDED.vh_db, vh_vv_db = EXCLUDED.vh_vv_db,
                   vv_anomaly_db = EXCLUDED.vv_anomaly_db, pixels = EXCLUDED.pixels,
                   engine_version = EXCLUDED.engine_version, computed_at = now()""",
            [(field_id, r.day, r.orbit, r.vv_db, r.vh_db, r.vh_vv_db,
              None if r.vv_anomaly != r.vv_anomaly else r.vv_anomaly, r.pixels, self.version) for r in rows])

    def replace_detections(self, field_id: int, kind: str, start: date, end: date, rows) -> None:
        """Replaces the detections of this kind within the window with the new ones.
        rows: (season_id, subtype, day_from, day_to, magnitude, patchy, details)"""
        with self.conn.cursor() as cur:
            cur.execute("""DELETE FROM engine.detection
                            WHERE field_id = %s AND kind = %s AND day_to BETWEEN %s AND %s""",
                        (field_id, kind, start, end))
        self._many("""
            INSERT INTO engine.detection(field_id, season_id, kind, subtype, day_from, day_to, magnitude,
                                         patchy, details, engine_version)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (field_id, kind, day_from, day_to) DO UPDATE
               SET season_id = EXCLUDED.season_id, subtype = EXCLUDED.subtype, magnitude = EXCLUDED.magnitude,
                   patchy = EXCLUDED.patchy, details = EXCLUDED.details,
                   engine_version = EXCLUDED.engine_version, detected_at = now()""",
            [(field_id, sid, kind, sub, d0, d1, mag, patchy, json.dumps(details), self.version)
             for sid, sub, d0, d1, mag, patchy, details in rows])

    # ------------------------------------------------------------------ season results
    def replace_water_balance(self, season_id: int, history, kc_source) -> None:
        with self.conn.cursor() as cur:
            cur.execute("DELETE FROM engine.water_balance_daily WHERE season_id = %s", (season_id,))
        self._many("""
            INSERT INTO engine.water_balance_daily(season_id, day, dap, kc, kc_source, zr_m, et0_mm, etc_mm,
                       etc_adj_mm, p_eff_mm, irrigation_mm, dp_mm, dr_mm, raw_mm, taw_mm, ks,
                       kcb, ke, evap_mm, de_mm, tew_mm, in_season, engine_version)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            [(season_id, s.day, s.dap, s.kc, kc_source(s.day), s.zr, s.et0, s.etc, s.etc_adj, s.p_eff,
              s.irrigation, s.dp, s.dr, s.raw, s.taw, s.ks, s.kcb, s.ke, s.evaporation, s.de, s.tew,
              s.in_season, self.version) for s in history])

    def upsert_recommendation(self, season_id: int, issued_on: date, r) -> None:
        with self.conn.cursor() as cur:
            cur.execute("""
                INSERT INTO engine.recommendation(season_id, issued_on, action, reason, target_day, net_mm,
                            gross_mm, dr_mm, raw_mm, taw_mm, expected_rain_mm, engine_version)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (season_id, issued_on) DO UPDATE
                   SET action = EXCLUDED.action, reason = EXCLUDED.reason, target_day = EXCLUDED.target_day,
                       net_mm = EXCLUDED.net_mm, gross_mm = EXCLUDED.gross_mm, dr_mm = EXCLUDED.dr_mm,
                       raw_mm = EXCLUDED.raw_mm, taw_mm = EXCLUDED.taw_mm,
                       expected_rain_mm = EXCLUDED.expected_rain_mm, engine_version = EXCLUDED.engine_version,
                       computed_at = now()""",
                (season_id, issued_on, r.action, r.reason, r.day, r.net_mm or None, r.gross_mm or None,
                 r.dr_mm, r.raw_mm, r.taw_mm, r.expected_rain_mm or None, self.version))

    def replace_disease(self, season_id: int, rows) -> None:
        """rows: (disease, day, favourable, level)"""
        with self.conn.cursor() as cur:
            cur.execute("DELETE FROM engine.disease_risk_daily WHERE season_id = %s", (season_id,))
        self._many("""INSERT INTO engine.disease_risk_daily(season_id, disease, day, favourable, level)
                      VALUES (%s, %s, %s, %s, %s)""", [(season_id, *r) for r in rows])

    def replace_assessment(self, season_id: int, rows) -> None:
        """rows: analysis.assessment.Assessment listesi."""
        with self.conn.cursor() as cur:
            cur.execute("DELETE FROM engine.assessment WHERE season_id = %s", (season_id,))
        self._many("""INSERT INTO engine.assessment(season_id, day, canopy, water, confidence, skipped, details,
                                                   engine_version)
                      VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s)""",
                   [(season_id, a.day, a.canopy, a.water, a.confidence, a.skipped, json.dumps(a.details), self.version)
                    for a in rows])

    def upsert_summary(self, season_id: int, **values) -> None:
        cols = ["green_up", "peak", "senescence", "green_days", "senescence_early_frac",
                "flowering_from", "flowering_to", "yield_ratio"]
        vals = [values.get(c) for c in cols]
        with self.conn.cursor() as cur:
            cur.execute(f"""
                INSERT INTO engine.season_summary(season_id, {", ".join(cols)}, engine_version)
                VALUES (%s, {", ".join(["%s"] * len(cols))}, %s)
                ON CONFLICT (season_id) DO UPDATE
                   SET {", ".join(f"{c} = EXCLUDED.{c}" for c in cols)},
                       engine_version = EXCLUDED.engine_version, updated_at = now()""",
                        [season_id, *vals, self.version])

    def upsert_asset(self, field_id: int, season_id: int | None, day: date | None, kind: str, fmt: str,
                     key: str, bounds_wkt: str | None, width: int, height: int) -> None:
        with self.conn.cursor() as cur:
            # The file name (storage_key) is unique and deterministic. If the same file was previously saved under another natural
            # key (e.g. the map of a day whose season changed), that old record is removed;
            # otherwise, because ON CONFLICT only looks at the natural key, a file name collision would blow up.
            cur.execute("""
                DELETE FROM engine.asset
                 WHERE storage_key = %s
                   AND (field_id, kind, format, coalesce(day, '-infinity'::date), coalesce(season_id, 0))
                       IS DISTINCT FROM (%s, %s, %s, coalesce(%s::date, '-infinity'::date), coalesce(%s::bigint, 0))""",
                (key, field_id, kind, fmt, day, season_id))
            cur.execute("""
                INSERT INTO engine.asset(field_id, season_id, day, kind, format, storage_key, bounds,
                                         width, height, engine_version)
                VALUES (%s, %s, %s, %s, %s, %s, ST_GeomFromText(%s, 4326), %s, %s, %s)
                ON CONFLICT (field_id, kind, format, (coalesce(day, '-infinity'::date)), (coalesce(season_id, 0)))
                DO UPDATE SET storage_key = EXCLUDED.storage_key, bounds = EXCLUDED.bounds,
                              width = EXCLUDED.width, height = EXCLUDED.height,
                              engine_version = EXCLUDED.engine_version, created_at = now()""",
                (field_id, season_id, day, kind, fmt, key, bounds_wkt, width, height, self.version))

    # ------------------------------------------------------------------
    def commit(self) -> None:
        self.conn.commit()

    def rollback(self) -> None:
        self.conn.rollback()

    def _many(self, sql: str, rows: list) -> None:
        if rows:
            with self.conn.cursor() as cur:
                cur.executemany(sql, rows)


def _f(v) -> float | None:
    return None if v is None else float(v)
