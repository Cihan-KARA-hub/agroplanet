package com.agro.web.irrigation;

import java.net.URI;
import java.util.List;

import com.agro.web.irrigation.IrrigationDtos.IrrigationRequest;
import com.agro.web.irrigation.IrrigationDtos.IrrigationResponse;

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
class IrrigationController {

    private final IrrigationService service;

    IrrigationController(IrrigationService service) {
        this.service = service;
    }

    @GetMapping("/api/seasons/{seasonId}/irrigations")
    List<IrrigationResponse> list(@PathVariable long seasonId) {
        return service.listForSeason(seasonId);
    }

    @PostMapping("/api/seasons/{seasonId}/irrigations")
    ResponseEntity<IrrigationResponse> create(@PathVariable long seasonId, @Valid @RequestBody IrrigationRequest req) {
        IrrigationResponse i = service.create(seasonId, req);
        return ResponseEntity.created(URI.create("/api/irrigations/" + i.id())).body(i);
    }

    @PutMapping("/api/irrigations/{id}")
    IrrigationResponse update(@PathVariable long id, @Valid @RequestBody IrrigationRequest req) {
        return service.update(id, req);
    }

    @DeleteMapping("/api/irrigations/{id}")
    ResponseEntity<Void> delete(@PathVariable long id) {
        service.delete(id);
        return ResponseEntity.noContent().build();
    }
}
