package com.agro.web.season;

import java.net.URI;
import java.util.List;

import com.agro.web.season.SeasonDtos.CreateSeasonRequest;
import com.agro.web.season.SeasonDtos.SeasonResponse;
import com.agro.web.season.SeasonDtos.UpdateSeasonRequest;

import jakarta.validation.Valid;

import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

@RestController
class SeasonController {

    private final SeasonService service;

    SeasonController(SeasonService service) {
        this.service = service;
    }

    @GetMapping("/api/fields/{fieldId}/seasons")
    List<SeasonResponse> list(@PathVariable long fieldId) {
        return service.listForField(fieldId);
    }

    @PostMapping("/api/fields/{fieldId}/seasons")
    ResponseEntity<SeasonResponse> create(@PathVariable long fieldId, @Valid @RequestBody CreateSeasonRequest req) {
        SeasonResponse s = service.create(fieldId, req);
        return ResponseEntity.created(URI.create("/api/seasons/" + s.id())).body(s);
    }

    @GetMapping("/api/seasons/{id}")
    SeasonResponse get(@PathVariable long id) {
        return service.get(id);
    }

    @PutMapping("/api/seasons/{id}")
    SeasonResponse update(@PathVariable long id, @Valid @RequestBody UpdateSeasonRequest req) {
        return service.update(id, req);
    }

    @DeleteMapping("/api/seasons/{id}")
    ResponseEntity<Void> delete(@PathVariable long id) {
        service.delete(id);
        return ResponseEntity.noContent().build();
    }
}
