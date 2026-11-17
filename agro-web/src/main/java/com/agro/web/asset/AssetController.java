package com.agro.web.asset;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;

import com.agro.web.common.error.NotFoundException;
import com.agro.web.field.FieldAccess;

import org.springframework.core.io.FileSystemResource;
import org.springframework.core.io.Resource;
import org.springframework.http.CacheControl;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;

/** Serves the images (map layers) the worker produced to their owner. */
@RestController
class AssetController {

    private final JdbcClient jdbc;
    private final FieldAccess fieldAccess;
    private final Path root;

    AssetController(JdbcClient jdbc, FieldAccess fieldAccess, AssetProperties props) {
        this.jdbc = jdbc;
        this.fieldAccess = fieldAccess;
        this.root = props.dir().toAbsolutePath().normalize();
    }

    @GetMapping("/api/assets/{id}")
    ResponseEntity<Resource> get(@PathVariable long id) {
        AssetRow a = jdbc.sql("SELECT field_id, storage_key, format FROM engine.asset WHERE id = ?")
                .param(id)
                .query((rs, i) -> new AssetRow(rs.getLong("field_id"), rs.getString("storage_key"),
                        rs.getString("format")))
                .optional()
                .orElseThrow(() -> new NotFoundException("Görsel", id));
        try {
            fieldAccess.requireOwned(a.fieldId());
        } catch (NotFoundException e) {
            throw new NotFoundException("Görsel", id);
        }
        Path file = root.resolve(a.storageKey()).normalize();
        if (!file.startsWith(root) || !Files.isRegularFile(file)) {   // the key cannot escape the folder
            throw new NotFoundException("Görsel", id);
        }
        return ResponseEntity.ok()
                .contentType(a.format().equals("png") ? MediaType.IMAGE_PNG : MediaType.APPLICATION_OCTET_STREAM)
                .cacheControl(CacheControl.maxAge(Duration.ofHours(1)).cachePrivate())
                .body(new FileSystemResource(file));
    }

    private record AssetRow(long fieldId, String storageKey, String format) {
    }
}
