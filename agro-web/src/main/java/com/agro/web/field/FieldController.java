package com.agro.web.field;

import java.net.URI;
import java.util.List;

import com.agro.web.field.FieldDtos.CreateFieldRequest;
import com.agro.web.field.FieldDtos.FieldResponse;
import com.agro.web.field.FieldDtos.UpdateFieldRequest;

import jakarta.validation.Valid;

import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/fields")
class FieldController {

    private final FieldService service;

    FieldController(FieldService service) {
        this.service = service;
    }

    @GetMapping
    List<FieldResponse> list(@RequestParam(defaultValue = "false") boolean includeArchived) {
        return service.list(includeArchived);
    }

    @GetMapping("/{id}")
    FieldResponse get(@PathVariable long id) {
        return service.get(id);
    }

    @PostMapping
    ResponseEntity<FieldResponse> create(@Valid @RequestBody CreateFieldRequest req) {
        FieldResponse f = service.create(req);
        return ResponseEntity.created(URI.create("/api/fields/" + f.id())).body(f);
    }

    @PatchMapping("/{id}")
    FieldResponse update(@PathVariable long id, @Valid @RequestBody UpdateFieldRequest req) {
        return service.update(id, req);
    }

    /** Archives the field (there is no permanent deletion). */
    @DeleteMapping("/{id}")
    ResponseEntity<Void> archive(@PathVariable long id) {
        service.archive(id);
        return ResponseEntity.noContent().build();
    }
}
