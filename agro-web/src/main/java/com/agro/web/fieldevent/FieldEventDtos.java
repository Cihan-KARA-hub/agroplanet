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
     * Oluşturma ve tam güncelleme (PUT) için aynı gövde. {@code seasonId} boşsa olay,
     * o tarihi kapsayan sezona kendiliğinden bağlanır (varsa).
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
