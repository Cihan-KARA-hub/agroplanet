package com.agro.web.field;

import java.time.Instant;

import com.agro.web.common.geo.GeoJsonCodec;
import com.agro.web.common.geo.GeoJsonGeometry;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

public final class FieldDtos {

    private FieldDtos() {
    }

    public record CreateFieldRequest(
            @NotBlank @Size(max = 100) String name,
            @NotNull @Valid GeoJsonGeometry geometry,
            SoilTexture soilTexture,
            IrrigationMethod irrigationMethod) {
    }

    /** Partial update: fields that are not sent (null) do not change. */
    public record UpdateFieldRequest(
            @Size(min = 1, max = 100) String name,
            @Valid GeoJsonGeometry geometry,
            SoilTexture soilTexture,
            IrrigationMethod irrigationMethod) {
    }

    public record FieldResponse(
            long id,
            String name,
            GeoJsonGeometry geometry,
            GeoJsonGeometry centroid,
            double areaM2,
            double areaDonum,
            SoilTexture soilTexture,
            IrrigationMethod irrigationMethod,
            Instant createdAt,
            Instant archivedAt) {

        private static final double M2_PER_DONUM = 1000.0;

        static FieldResponse from(Field f) {
            double area = f.getAreaM2() == null ? 0 : f.getAreaM2();
            return new FieldResponse(f.getId(), f.getName(), GeoJsonCodec.toGeoJson(f.getGeom()),
                    f.getCentroid() == null ? null : GeoJsonCodec.toGeoJson(f.getCentroid()),
                    Math.round(area), Math.round(area / M2_PER_DONUM * 10) / 10.0,
                    f.getSoilTexture(), f.getIrrigationMethod(), f.getCreatedAt(), f.getArchivedAt());
        }
    }
}
