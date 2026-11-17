package com.agro.web.common.geo;

import java.util.List;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;

/**
 * GeoJSON geometrisi (RFC 7946): {@code {"type": "Polygon", "coordinates": [...]}}.
 * Koordinatlar [boylam, enlem] sırasında, WGS84. Tarla için Polygon ya da MultiPolygon.
 */
public record GeoJsonGeometry(@NotBlank String type, @NotNull List<?> coordinates) {
}
