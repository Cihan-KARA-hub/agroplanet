package com.agro.web.analysis;

import java.time.Clock;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import com.agro.web.analysis.AnalysisQueries.DiseaseRow;
import com.agro.web.analysis.SeasonAnalysis.DiseaseRisk;
import com.agro.web.analysis.SeasonAnalysis.RiskDay;
import com.agro.web.analysis.SeasonAnalysis.Window;
import com.agro.web.field.Field;
import com.agro.web.field.FieldAccess;
import com.agro.web.season.Season;
import com.agro.web.season.SeasonAccess;
import com.agro.web.season.SeasonDtos.SeasonResponse;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@Transactional(readOnly = true)
public class AnalysisService {

    /** Same as the window in the worker: bare soil before sowing and stubble after harvest should be visible. */
    static final int PAD_BEFORE_DAYS = 30;
    static final int PAD_AFTER_DAYS = 20;

    private final AnalysisQueries queries;
    private final SeasonAccess seasonAccess;
    private final FieldAccess fieldAccess;
    private final Clock clock;

    public AnalysisService(AnalysisQueries queries, SeasonAccess seasonAccess, FieldAccess fieldAccess,
                           Clock clock) {
        this.queries = queries;
        this.seasonAccess = seasonAccess;
        this.fieldAccess = fieldAccess;
        this.clock = clock;
    }

    public SeasonAnalysis forSeason(long seasonId) {
        Season s = seasonAccess.requireOwned(seasonId);
        Field f = fieldAccess.requireOwned(s.getFieldId());
        Window w = window(s, LocalDate.now(clock));
        long fid = f.getId();
        return new SeasonAnalysis(
                SeasonResponse.from(s),
                f.getName(),
                w,
                queries.summary(seasonId).orElse(null),
                queries.latestRecommendation(seasonId).orElse(null),
                queries.optical(fid, w.from(), w.to()),
                queries.radar(fid, w.from(), w.to()),
                queries.waterBalance(seasonId),
                queries.weather(fid, w.from(), w.to()),
                queries.latestForecast(fid).orElse(null),
                queries.detections(fid, w.from(), w.to()),
                queries.assessments(seasonId),
                disease(seasonId),
                queries.images(fid, seasonId, w.from(), w.to()),
                queries.lastRun(fid).orElse(null));
    }

    static Window window(Season s, LocalDate today) {
        LocalDate end = s.endOrNull() != null ? s.endOrNull() : today;
        LocalDate to = end.plusDays(PAD_AFTER_DAYS);
        return new Window(s.getPlantingDate().minusDays(PAD_BEFORE_DAYS), to.isAfter(today) ? today : to);
    }

    private List<DiseaseRisk> disease(long seasonId) {
        Map<String, List<RiskDay>> byDisease = new LinkedHashMap<>();
        queries.diseasesAnalysed(seasonId).forEach(d -> byDisease.put(d, new ArrayList<>()));
        for (DiseaseRow r : queries.diseaseRisk(seasonId)) {
            byDisease.computeIfAbsent(r.disease(), k -> new ArrayList<>()).add(new RiskDay(r.day(), r.level()));
        }
        return byDisease.entrySet().stream().map(e -> new DiseaseRisk(e.getKey(), e.getValue())).toList();
    }
}
