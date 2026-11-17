package com.agro.web.irrigation;

import java.time.LocalDate;

import com.agro.web.field.IrrigationMethod;

import jakarta.validation.constraints.DecimalMax;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;
import jakarta.validation.constraints.Size;

public final class IrrigationDtos {

    private IrrigationDtos() {
    }

    /** Oluşturma ve tam güncelleme (PUT) için aynı gövde. */
    public record IrrigationRequest(
            @NotNull LocalDate day,
            @NotNull @Positive @DecimalMax("500") Float grossMm,
            IrrigationMethod method,
            @Size(max = 500) String note) {
    }

    public record IrrigationResponse(long id, long seasonId, LocalDate day, float grossMm,
                                     IrrigationMethod method, String note) {

        static IrrigationResponse from(Irrigation i) {
            return new IrrigationResponse(i.getId(), i.getSeasonId(), i.getDay(), i.getGrossMm(),
                    i.getMethod(), i.getNote());
        }
    }
}
