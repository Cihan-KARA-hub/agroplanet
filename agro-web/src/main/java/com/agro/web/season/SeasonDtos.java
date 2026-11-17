package com.agro.web.season;

import java.time.Instant;
import java.time.LocalDate;
import java.util.List;

import jakarta.validation.constraints.AssertTrue;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.PositiveOrZero;
import jakarta.validation.constraints.Size;

public final class SeasonDtos {

    private SeasonDtos() {
    }

    public record CreateSeasonRequest(
            @NotNull Crop crop,
            @NotNull LocalDate plantingDate,
            LocalDate expectedEnd,
            LocalDate harvestDate,
            @Size(min = 4, max = 4) List<@NotNull @Min(1) @Max(300) Integer> stageDays,
            @PositiveOrZero Float normalYieldKgDa,
            @PositiveOrZero Float actualYieldKgDa,
            @Size(max = 2000) String notes) {

        @AssertTrue(message = "Hasat ve beklenen bitiş ekimden önce olamaz.")
        boolean isDateOrderValid() {
            return plantingDate == null
                    || ((harvestDate == null || !harvestDate.isBefore(plantingDate))
                        && (expectedEnd == null || !expectedEnd.isBefore(plantingDate)));
        }

        @AssertTrue(message = "Sezon bir yıldan uzun olamaz; ekim ve hasat tarihlerini (özellikle yılı) kontrol et.")
        boolean isLengthPlausible() {
            return !Season.tooLong(plantingDate, harvestDate) && !Season.tooLong(plantingDate, expectedEnd);
        }
    }

    /**
     * Full update (PUT): all fields except the crop change to the values sent.
     * The crop does not change; if the wrong crop was entered, the season is deleted and reopened.
     */
    public record UpdateSeasonRequest(
            @NotNull LocalDate plantingDate,
            LocalDate expectedEnd,
            LocalDate harvestDate,
            @Size(min = 4, max = 4) List<@NotNull @Min(1) @Max(300) Integer> stageDays,
            @PositiveOrZero Float normalYieldKgDa,
            @PositiveOrZero Float actualYieldKgDa,
            @Size(max = 2000) String notes) {
    }

    public record SeasonResponse(
            long id,
            long fieldId,
            Crop crop,
            LocalDate plantingDate,
            LocalDate expectedEnd,
            LocalDate harvestDate,
            List<Integer> stageDays,
            Float normalYieldKgDa,
            Float actualYieldKgDa,
            String notes,
            boolean open,
            Instant createdAt) {

        public static SeasonResponse from(Season s) {
            Integer[] st = s.getStageDays();
            return new SeasonResponse(s.getId(), s.getFieldId(), s.getCrop(), s.getPlantingDate(),
                    s.getExpectedEnd(), s.getHarvestDate(), st == null ? null : List.of(st),
                    s.getNormalYieldKgDa(), s.getActualYieldKgDa(), s.getNotes(), s.isOpen(), s.getCreatedAt());
        }
    }
}
