package com.agro.web.analysis;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;

@RestController
class AnalysisController {

    private final AnalysisService service;

    AnalysisController(AnalysisService service) {
        this.service = service;
    }

    /** All data for the season page: satellite, radar, water balance, detections, disease, maps, recommendation. */
    @GetMapping("/api/seasons/{id}/analysis")
    SeasonAnalysis forSeason(@PathVariable long id) {
        return service.forSeason(id);
    }
}
