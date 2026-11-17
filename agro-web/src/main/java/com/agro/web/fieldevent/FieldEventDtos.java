package com.agro.web.fieldevent;

import java.time.Instant;
import java.time.LocalDate;

import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

public final class FieldEventDtos {

    private FieldEventDtos() {
    }

    /**
     * The same body for creation and full update (PUT). If {@code seasonId} is empty the event is
     * automatically attached to the season covering that date (if any).
     */
    public record FieldEventRequest(
            @NotNull FieldEventKind kind,
            @NotNull LocalDate day,
            LocalDate dayEnd,
            Long seasonId,
            @Size(max = 200) String detail,
            @Size(max = 200) String product,
            @Min(1) @Max(5) Short severity,
            @Size(max = 2000) String note) {
    }

    public record FieldEventResponse(long id, long fieldId, Long seasonId, FieldEventKind kind, LocalDate day,
                                     LocalDate dayEnd, String detail, String product, Short severity,
                                     String note, Instant createdAt) {

        static FieldEventResponse from(FieldEvent e) {
            return new FieldEventResponse(e.getId(), e.getFieldId(), e.getSeasonId(), e.getKind(), e.getDay(),
                    e.getDayEnd(), e.getDetail(), e.getProduct(), e.getSeverity(), e.getNote(), e.getCreatedAt());
        }
    }
}
