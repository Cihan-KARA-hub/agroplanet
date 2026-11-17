package com.agro.web.common.geo;

import java.util.List;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;

/**
 * GeoJSON geometrisi (RFC 7946): {@code {"type": "Polygon", "coordinates": [...]}}.
 * Coordinates are in [longitude, latitude] order, WGS84. Polygon or MultiPolygon for a field.
 */
public record GeoJsonGeometry(@NotBlank String type, @NotNull List<?> coordinates) {
}
