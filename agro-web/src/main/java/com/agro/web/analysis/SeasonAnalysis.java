package com.agro.web.analysis;

import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import java.util.Map;

import com.agro.web.season.SeasonDtos.SeasonResponse;

/**
 * The analysis results of a season (what the agro-engine worker wrote to the engine schema).
 * If the worker has not processed it yet, the lists are empty and {@code summary} and {@code lastRun} are null.
 */
public record SeasonAnalysis(
        SeasonResponse season,
        String fieldName,
        Window window,
        Summary summary,
        Recommendation recommendation,
        List<OpticalPoint> optical,
        List<RadarPoint> radar,
        List<WaterBalanceDay> waterBalance,
        List<WeatherDay> weather,
        Forecast forecast,
        List<Detection> detections,
        List<Assessment> assessments,
        List<DiseaseRisk> disease,
        List<Image> images,
        LastRun lastRun) {

    /** The range the charts cover: from 30 days before sowing to 20 days after the end of the season. */
    public record Window(LocalDate from, LocalDate to) {
    }

    public record Summary(LocalDate greenUp, LocalDate peak, LocalDate senescence, Float greenDays,
                          Float senescenceEarlyFrac, LocalDate floweringFrom, LocalDate floweringTo,
                          Float yieldRatio, Instant updatedAt) {
    }

    public record Recommendation(LocalDate issuedOn, String action, String reason, LocalDate targetDay,
                                 Float netMm, Float grossMm, float drMm, float rawMm, float tawMm,
                                 Float expectedRainMm) {
    }

    /**
     * Satellite observation; on a cloudy or hazy day the indices are null. ESA biophysical values: lai (m²/m²),
     * cab leaf chlorophyll (µg/cm² leaf), cw leaf water (g/cm² leaf), ccc/cwc canopy totals;
     * null for old days without extra bands. bioLowConfidence: most pixels are outside the model's domain.
     */
    public record OpticalPoint(LocalDate day, float validFrac, Float ndvi, Float ndviP10, Float ndviP90,
                               Float ndre, Float ndmi, boolean hazy, String note, Float lai, Float laiP10,
                               Float laiP90, Float ccc, Float cwc, Float fcover, Float cab, Float cw,
                               Boolean bioLowConfidence, Boolean anglesApprox) {
    }

    /**
     * The crop and water assessment of a clear satellite day. canopy: normal | sararma | yaprak_kaybi;
     * water: normal | su_stresi | kontrol | model_kuru; skipped: the reason if it was not assessed.
     */
    public record Assessment(LocalDate day, String canopy, String water, String confidence, String skipped,
                             Map<String, Object> details) {
    }

    public record RadarPoint(LocalDate day, String orbit, float vvDb, float vhVvDb, Float vvAnomalyDb) {
    }

    /**
     * One day of the FAO-56 water balance (dual coefficient method). dr: the water deficit in the root zone, taw: the available water
     * the soil the roots reach can hold, raw: the part the plant can draw without difficulty,
     * ks &lt; 1: water stress. kc = kcb (plant transpiration) + ke (evaporation from the soil); evapMm = ke · ET0.
     * kcb, ke, evapMm, inSeason are null in records from before the dual coefficient method.
     */
    public record WaterBalanceDay(LocalDate day, int dap, float kc, String kcSource, float zrM, float et0Mm,
                                  float etcMm, float etcAdjMm, float pEffMm, float irrigationMm, float dpMm,
                                  float drMm, float rawMm, float tawMm, float ks, Float kcb, Float ke,
                                  Float evapMm, Boolean inSeason) {
    }

    /** Observed daily weather (what the worker took from the archive). Temperatures may be empty in old records. */
    public record WeatherDay(LocalDate day, Float tminC, Float tmaxC, float precipMm, float et0Mm) {
    }

    /** The field's latest forecast received; null if the worker never received a forecast. */
    public record Forecast(LocalDate issuedOn, List<WeatherDay> days) {
    }

    /** The model's detection: an NDVI drop (subtype = drop type) or radar wetting (rain / irrigation candidate). */
    public record Detection(String kind, String subtype, LocalDate dayFrom, LocalDate dayTo, Float magnitude,
                            Boolean patchy) {
    }

    /** Daily risk per disease: only medium and high days (low days are not sent). */
    public record DiseaseRisk(String disease, List<RiskDay> days) {
    }

    public record RiskDay(LocalDate day, String level) {
    }

    /** The image placed on top of the field on the map. bounds: [[south, west], [north, east]]. */
    public record Image(long id, LocalDate day, String kind, String url, double[][] bounds) {
    }

    public record LastRun(Instant finishedAt, String status, Map<String, Object> steps) {
    }
}
