package com.agro.web.fieldevent;

import java.net.URI;
import java.time.LocalDate;
import java.util.List;

import com.agro.web.fieldevent.FieldEventDtos.FieldEventRequest;
import com.agro.web.fieldevent.FieldEventDtos.FieldEventResponse;

import jakarta.validation.Valid;

import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
class FieldEventController {

    private final FieldEventService service;

    FieldEventController(FieldEventService service) {
        this.service = service;
    }

    @GetMapping("/api/fields/{fieldId}/events")
    List<FieldEventResponse> list(@PathVariable long fieldId,
                                  @RequestParam(required = false) LocalDate from,
                                  @RequestParam(required = false) LocalDate to) {
        return service.listForField(fieldId, from, to);
    }

    @PostMapping("/api/fields/{fieldId}/events")
    ResponseEntity<FieldEventResponse> create(@PathVariable long fieldId, @Valid @RequestBody FieldEventRequest req) {
        FieldEventResponse e = service.create(fieldId, req);
        return ResponseEntity.created(URI.create("/api/events/" + e.id())).body(e);
    }

    @PutMapping("/api/events/{id}")
    FieldEventResponse update(@PathVariable long id, @Valid @RequestBody FieldEventRequest req) {
        return service.update(id, req);
    }

    @DeleteMapping("/api/events/{id}")
    ResponseEntity<Void> delete(@PathVariable long id) {
        service.delete(id);
        return ResponseEntity.noContent().build();
    }
}
