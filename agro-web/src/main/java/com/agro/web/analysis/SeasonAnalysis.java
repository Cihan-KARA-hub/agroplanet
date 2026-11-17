package com.agro.web.analysis;

import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import java.util.Map;

import com.agro.web.season.SeasonDtos.SeasonResponse;

/**
 * Bir sezonun analiz sonuçları (agro-engine worker'ının engine şemasına yazdıkları).
 * Worker henüz işlemediyse listeler boş, {@code summary} ve {@code lastRun} null olur.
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

    /** Grafiklerin kapsadığı aralık: ekimden 30 gün önce – sezon sonundan 20 gün sonra. */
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
     * Uydu gözlemi; bulutlu ya da puslu günde indeksler null. ESA biyofiziksel değerleri: lai (m²/m²),
     * cab yaprak klorofili (µg/cm² yaprak), cw yaprak suyu (g/cm² yaprak), ccc/cwc kanopi toplamları;
     * ek bantlar olmayan eski günlerde null. bioLowConfidence: piksellerin çoğu modelin tanım alanı dışında.
     */
    public record OpticalPoint(LocalDate day, float validFrac, Float ndvi, Float ndviP10, Float ndviP90,
                               Float ndre, Float ndmi, boolean hazy, String note, Float lai, Float laiP10,
                               Float laiP90, Float ccc, Float cwc, Float fcover, Float cab, Float cw,
                               Boolean bioLowConfidence, Boolean anglesApprox) {
    }

    /**
     * Bir net uydu gününün bitki ve su değerlendirmesi. canopy: normal | sararma | yaprak_kaybi;
     * water: normal | su_stresi | kontrol | model_kuru; skipped: değerlendirilmediyse sebebi.
     */
    public record Assessment(LocalDate day, String canopy, String water, String confidence, String skipped,
                             Map<String, Object> details) {
    }

    public record RadarPoint(LocalDate day, String orbit, float vvDb, float vhVvDb, Float vvAnomalyDb) {
    }

    /**
     * FAO-56 su dengesinin bir günü (çift katsayılı yöntem). dr: kök bölgesindeki su açığı, taw: kökün
     * ulaştığı toprağın tutabildiği kullanılabilir su, raw: bitkinin zorlanmadan çekebildiği kısmı,
     * ks &lt; 1: su stresi. kc = kcb (bitkinin terlemesi) + ke (topraktan buharlaşma); evapMm = ke · ET0.
     * kcb, ke, evapMm, inSeason çift katsayıdan önceki kayıtlarda null.
     */
    public record WaterBalanceDay(LocalDate day, int dap, float kc, String kcSource, float zrM, float et0Mm,
                                  float etcMm, float etcAdjMm, float pEffMm, float irrigationMm, float dpMm,
                                  float drMm, float rawMm, float tawMm, float ks, Float kcb, Float ke,
                                  Float evapMm, Boolean inSeason) {
    }

    /** Gözlenen günlük hava (worker'ın arşivden aldığı). Sıcaklıklar eski kayıtlarda boş olabilir. */
    public record WeatherDay(LocalDate day, Float tminC, Float tmaxC, float precipMm, float et0Mm) {
    }

    /** Tarlanın en son alınan tahmini; worker hiç tahmin almadıysa null. */
    public record Forecast(LocalDate issuedOn, List<WeatherDay> days) {
    }

    /** Modelin tespiti: NDVI düşüşü (subtype = düşüş türü) ya da radar ıslanması (yağmur / sulama adayı). */
    public record Detection(String kind, String subtype, LocalDate dayFrom, LocalDate dayTo, Float magnitude,
                            Boolean patchy) {
    }

    /** Hastalık başına günlük risk: yalnızca orta ve yüksek günler (düşük günler gönderilmez). */
    public record DiseaseRisk(String disease, List<RiskDay> days) {
    }

    public record RiskDay(LocalDate day, String level) {
    }

    /** Haritada tarlanın üstüne konan görüntü. bounds: [[güney, batı], [kuzey, doğu]]. */
    public record Image(long id, LocalDate day, String kind, String url, double[][] bounds) {
    }

    public record LastRun(Instant finishedAt, String status, Map<String, Object> steps) {
    }
}
