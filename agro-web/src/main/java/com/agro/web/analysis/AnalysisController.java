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

    /** Sezon sayfasının bütün verisi: uydu, radar, su dengesi, tespitler, hastalık, haritalar, öneri. */
    @GetMapping("/api/seasons/{id}/analysis")
    SeasonAnalysis forSeason(@PathVariable long id) {
        return service.forSeason(id);
    }
}
