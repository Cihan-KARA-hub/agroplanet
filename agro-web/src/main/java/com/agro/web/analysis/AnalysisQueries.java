package com.agro.web.analysis;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import java.util.Map;
import java.util.Optional;

import com.agro.web.analysis.SeasonAnalysis.Assessment;
import com.agro.web.analysis.SeasonAnalysis.Detection;
import com.agro.web.analysis.SeasonAnalysis.Forecast;
import com.agro.web.analysis.SeasonAnalysis.Image;
import com.agro.web.analysis.SeasonAnalysis.LastRun;
import com.agro.web.analysis.SeasonAnalysis.OpticalPoint;
import com.agro.web.analysis.SeasonAnalysis.RadarPoint;
import com.agro.web.analysis.SeasonAnalysis.Recommendation;
import com.agro.web.analysis.SeasonAnalysis.Summary;
import com.agro.web.analysis.SeasonAnalysis.WaterBalanceDay;
import com.agro.web.analysis.SeasonAnalysis.WeatherDay;

import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

import tools.jackson.core.type.TypeReference;
import tools.jackson.databind.ObjectMapper;

/**
 * Read-only queries from the engine schema. These tables belong to the worker; the application only reads them
 * (the agro_app role has no write permission), so plain SQL and records instead of a JPA entity.
 */
@Repository
class AnalysisQueries {

    private static final TypeReference<Map<String, Object>> MAP = new TypeReference<>() {
    };

    private final JdbcClient jdbc;
    private final ObjectMapper json;

    AnalysisQueries(JdbcClient jdbc, ObjectMapper json) {
        this.jdbc = jdbc;
        this.json = json;
    }

    Optional<Summary> summary(long seasonId) {
        return jdbc.sql("""
                        SELECT green_up, peak, senescence, green_days, senescence_early_frac,
                               flowering_from, flowering_to, yield_ratio, updated_at
                          FROM engine.season_summary WHERE season_id = ?""")
                .param(seasonId)
                .query((rs, i) -> new Summary(date(rs, "green_up"), date(rs, "peak"), date(rs, "senescence"),
                        flt(rs, "green_days"), flt(rs, "senescence_early_frac"), date(rs, "flowering_from"),
                        date(rs, "flowering_to"), flt(rs, "yield_ratio"), instant(rs, "updated_at")))
                .optional();
    }

    /** The season's latest recommendation. */
    Optional<Recommendation> latestRecommendation(long seasonId) {
        return jdbc.sql("""
                        SELECT issued_on, action, reason, target_day, net_mm, gross_mm, dr_mm, raw_mm, taw_mm,
                               expected_rain_mm
                          FROM engine.recommendation WHERE season_id = ?
                         ORDER BY issued_on DESC LIMIT 1""")
                .param(seasonId)
                .query((rs, i) -> new Recommendation(date(rs, "issued_on"), rs.getString("action"),
                        rs.getString("reason"), date(rs, "target_day"), flt(rs, "net_mm"), flt(rs, "gross_mm"),
                        rs.getFloat("dr_mm"), rs.getFloat("raw_mm"), rs.getFloat("taw_mm"),
                        flt(rs, "expected_rain_mm")))
                .optional();
    }

    List<OpticalPoint> optical(long fieldId, LocalDate from, LocalDate to) {
        return jdbc.sql("""
                        SELECT day, valid_frac, ndvi, ndvi_p10, ndvi_p90, ndre, ndmi, hazy, note,
                               lai, lai_p10, lai_p90, ccc, cwc, fcover, cab, cw, bio_low_confidence, angles_approx
                          FROM engine.optical_obs WHERE field_id = ? AND day BETWEEN ? AND ? ORDER BY day""")
                .params(fieldId, from, to)
                .query((rs, i) -> new OpticalPoint(date(rs, "day"), rs.getFloat("valid_frac"), flt(rs, "ndvi"),
                        flt(rs, "ndvi_p10"), flt(rs, "ndvi_p90"), flt(rs, "ndre"), flt(rs, "ndmi"),
                        rs.getBoolean("hazy"), rs.getString("note"), flt(rs, "lai"), flt(rs, "lai_p10"),
                        flt(rs, "lai_p90"), flt(rs, "ccc"), flt(rs, "cwc"), flt(rs, "fcover"), flt(rs, "cab"),
                        flt(rs, "cw"), (Boolean) rs.getObject("bio_low_confidence"),
                        (Boolean) rs.getObject("angles_approx")))
                .list();
    }

    List<Assessment> assessments(long seasonId) {
        return jdbc.sql("""
                        SELECT day, canopy, water, confidence, skipped, details::text AS details
                          FROM engine.assessment WHERE season_id = ? ORDER BY day""")
                .param(seasonId)
                .query((rs, i) -> new Assessment(date(rs, "day"), rs.getString("canopy"), rs.getString("water"),
                        rs.getString("confidence"), rs.getString("skipped"),
                        json.readValue(rs.getString("details"), MAP)))
                .list();
    }

    List<RadarPoint> radar(long fieldId, LocalDate from, LocalDate to) {
        return jdbc.sql("""
                        SELECT day, orbit, vv_db, vh_vv_db, vv_anomaly_db
                          FROM engine.radar_obs WHERE field_id = ? AND day BETWEEN ? AND ? ORDER BY day, orbit""")
                .params(fieldId, from, to)
                .query((rs, i) -> new RadarPoint(date(rs, "day"), rs.getString("orbit"), rs.getFloat("vv_db"),
                        rs.getFloat("vh_vv_db"), flt(rs, "vv_anomaly_db")))
                .list();
    }

    List<WaterBalanceDay> waterBalance(long seasonId) {
        return jdbc.sql("""
                        SELECT day, dap, kc, kc_source, zr_m, et0_mm, etc_mm, etc_adj_mm, p_eff_mm, irrigation_mm,
                               dp_mm, dr_mm, raw_mm, taw_mm, ks, kcb, ke, evap_mm, in_season
                          FROM engine.water_balance_daily WHERE season_id = ? ORDER BY day""")
                .param(seasonId)
                .query((rs, i) -> new WaterBalanceDay(date(rs, "day"), rs.getInt("dap"), rs.getFloat("kc"),
                        rs.getString("kc_source"), rs.getFloat("zr_m"), rs.getFloat("et0_mm"),
                        rs.getFloat("etc_mm"), rs.getFloat("etc_adj_mm"), rs.getFloat("p_eff_mm"),
                        rs.getFloat("irrigation_mm"), rs.getFloat("dp_mm"), rs.getFloat("dr_mm"),
                        rs.getFloat("raw_mm"), rs.getFloat("taw_mm"), rs.getFloat("ks"), flt(rs, "kcb"),
                        flt(rs, "ke"), flt(rs, "evap_mm"), (Boolean) rs.getObject("in_season")))
                .list();
    }

    List<WeatherDay> weather(long fieldId, LocalDate from, LocalDate to) {
        return jdbc.sql("""
                        SELECT day, tmin_c, tmax_c, precip_mm, et0_mm
                          FROM engine.weather_daily WHERE field_id = ? AND day BETWEEN ? AND ? ORDER BY day""")
                .params(fieldId, from, to)
                .query((rs, i) -> weatherDay(rs))
                .list();
    }

    /** The latest published forecast (publication day and after). */
    Optional<Forecast> latestForecast(long fieldId) {
        List<LocalDate> issued = jdbc.sql("SELECT max(issued_on) FROM engine.forecast_daily WHERE field_id = ?")
                .param(fieldId).query(LocalDate.class).list();
        LocalDate on = issued.isEmpty() ? null : issued.getFirst();
        if (on == null) {
            return Optional.empty();
        }
        List<WeatherDay> days = jdbc.sql("""
                        SELECT day, tmin_c, tmax_c, precip_mm, et0_mm
                          FROM engine.forecast_daily WHERE field_id = ? AND issued_on = ? ORDER BY day""")
                .params(fieldId, on)
                .query((rs, i) -> weatherDay(rs))
                .list();
        return Optional.of(new Forecast(on, days));
    }

    private static WeatherDay weatherDay(ResultSet rs) throws SQLException {
        return new WeatherDay(date(rs, "day"), flt(rs, "tmin_c"), flt(rs, "tmax_c"), rs.getFloat("precip_mm"),
                rs.getFloat("et0_mm"));
    }

    List<Detection> detections(long fieldId, LocalDate from, LocalDate to) {
        return jdbc.sql("""
                        SELECT kind, subtype, day_from, day_to, magnitude, patchy
                          FROM engine.detection WHERE field_id = ? AND day_to BETWEEN ? AND ?
                         ORDER BY day_to, kind""")
                .params(fieldId, from, to)
                .query((rs, i) -> new Detection(rs.getString("kind"), rs.getString("subtype"),
                        date(rs, "day_from"), date(rs, "day_to"), flt(rs, "magnitude"),
                        (Boolean) rs.getObject("patchy")))
                .list();
    }

    /** (disease, day, level) — only medium and high days. */
    List<DiseaseRow> diseaseRisk(long seasonId) {
        return jdbc.sql("""
                        SELECT disease, day, level FROM engine.disease_risk_daily
                         WHERE season_id = ? AND level <> 'dusuk' ORDER BY disease, day""")
                .param(seasonId)
                .query((rs, i) -> new DiseaseRow(rs.getString("disease"), date(rs, "day"), rs.getString("level")))
                .list();
    }

    /** Whether the disease module ran for this season (there is a record even if there is no risk at all). */
    List<String> diseasesAnalysed(long seasonId) {
        return jdbc.sql("SELECT DISTINCT disease FROM engine.disease_risk_daily WHERE season_id = ? ORDER BY 1")
                .param(seasonId).query(String.class).list();
    }

    record DiseaseRow(String disease, LocalDate day, String level) {
    }

    /** Dated maps in the date range and the season's summary maps. */
    List<Image> images(long fieldId, long seasonId, LocalDate from, LocalDate to) {
        return jdbc.sql("""
                        SELECT id, day, kind,
                               ST_YMin(bounds) AS s, ST_XMin(bounds) AS w, ST_YMax(bounds) AS n, ST_XMax(bounds) AS e
                          FROM engine.asset
                         WHERE field_id = ? AND format = 'png'
                           AND ((day BETWEEN ? AND ?) OR (day IS NULL AND season_id = ?))
                         ORDER BY day NULLS FIRST, kind""")
                .params(fieldId, from, to, seasonId)
                .query((rs, i) -> new Image(rs.getLong("id"), date(rs, "day"), rs.getString("kind"),
                        "/api/assets/" + rs.getLong("id"),
                        rs.getObject("s") == null ? null : new double[][]{
                                {rs.getDouble("s"), rs.getDouble("w")}, {rs.getDouble("n"), rs.getDouble("e")}}))
                .list();
    }

    Optional<LastRun> lastRun(long fieldId) {
        return jdbc.sql("""
                        SELECT finished_at, status, steps::text AS steps FROM engine.run_field
                         WHERE field_id = ? ORDER BY started_at DESC LIMIT 1""")
                .param(fieldId)
                .query((rs, i) -> new LastRun(instant(rs, "finished_at"), rs.getString("status"),
                        json.readValue(rs.getString("steps"), MAP)))
                .optional();
    }

    // ------------------------------------------------------------------ helpers

    private static LocalDate date(ResultSet rs, String col) throws SQLException {
        return rs.getObject(col, LocalDate.class);
    }

    private static Float flt(ResultSet rs, String col) throws SQLException {
        float v = rs.getFloat(col);
        return rs.wasNull() ? null : v;
    }

    private static Instant instant(ResultSet rs, String col) throws SQLException {
        Timestamp t = rs.getTimestamp(col);
        return t == null ? null : t.toInstant();
    }
}
