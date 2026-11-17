package com.agro.web.season;

import java.time.Instant;
import java.time.LocalDate;

import com.agro.web.common.error.ValidationException;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

import org.hibernate.annotations.Generated;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.generator.EventType;
import org.hibernate.type.SqlTypes;

/**
 * One sowing period of a field. The water balance, recommendations and disease risk are tied to the season.
 * A season without a harvest date counts as open; it must be closed first for a new season on the same field.
 */
@Entity
@Table(name = "season", schema = "app")
public class Season {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "field_id", nullable = false, updatable = false)
    private Long fieldId;

    @Column(nullable = false, updatable = false)
    private Crop crop;

    @Column(name = "planting_date", nullable = false)
    private LocalDate plantingDate;

    @Column(name = "expected_end")
    private LocalDate expectedEnd;

    @Column(name = "harvest_date")
    private LocalDate harvestDate;

    /** Stage lengths (days): initial, development, mid, late. If empty, the crop's default. */
    @JdbcTypeCode(SqlTypes.ARRAY)
    @Column(name = "stage_days")
    private Integer[] stageDays;

    @Column(name = "normal_yield_kg_da")
    private Float normalYieldKgDa;

    @Column(name = "actual_yield_kg_da")
    private Float actualYieldKgDa;

    private String notes;

    @Generated(event = EventType.INSERT)
    @Column(name = "created_at", insertable = false, updatable = false)
    private Instant createdAt;

    /** None of the supported crops lasts longer than a year; anything longer is most likely the wrong year. */
    public static final int MAX_SEASON_DAYS = 365;

    static boolean tooLong(LocalDate planting, LocalDate end) {
        return planting != null && end != null && java.time.temporal.ChronoUnit.DAYS.between(planting, end) >= MAX_SEASON_DAYS;
    }

    protected Season() {
        // JPA
    }

    public Season(long fieldId, Crop crop, LocalDate plantingDate) {
        this.fieldId = fieldId;
        this.crop = crop;
        this.plantingDate = plantingDate;
    }

    /** Changes the calendar; rejects it if the date order is inconsistent. */
    public void reschedule(LocalDate plantingDate, LocalDate expectedEnd, LocalDate harvestDate) {
        if (expectedEnd != null && expectedEnd.isBefore(plantingDate)) {
            throw new ValidationException("Beklenen bitiş ekimden önce olamaz.");
        }
        if (harvestDate != null && harvestDate.isBefore(plantingDate)) {
            throw new ValidationException("Hasat ekimden önce olamaz.");
        }
        if (tooLong(plantingDate, harvestDate) || tooLong(plantingDate, expectedEnd)) {
            throw new ValidationException("Sezon " + MAX_SEASON_DAYS + " günden uzun olamaz; ekim ve hasat "
                    + "tarihlerini (özellikle yılı) kontrol et.");
        }
        this.plantingDate = plantingDate;
        this.expectedEnd = expectedEnd;
        this.harvestDate = harvestDate;
    }

    public void setStageDays(Integer[] stageDays) {
        if (stageDays != null && stageDays.length != 4) {
            throw new ValidationException("Dönem uzunlukları dört sayı olmalı: başlangıç, gelişme, orta, son.");
        }
        this.stageDays = stageDays == null ? null : stageDays.clone();
    }

    public void setYields(Float normalYieldKgDa, Float actualYieldKgDa) {
        this.normalYieldKgDa = normalYieldKgDa;
        this.actualYieldKgDa = actualYieldKgDa;
    }

    public void setNotes(String notes) {
        this.notes = notes;
    }

    public boolean isOpen() {
        return harvestDate == null;
    }

    /** The last day of the season (harvest, otherwise the expected end); open-ended (null) if neither exists. */
    public LocalDate endOrNull() {
        return harvestDate != null ? harvestDate : expectedEnd;
    }

    public boolean covers(LocalDate day) {
        LocalDate end = endOrNull();
        return !day.isBefore(plantingDate) && (end == null || !day.isAfter(end));
    }

    public Long getId() { return id; }
    public Long getFieldId() { return fieldId; }
    public Crop getCrop() { return crop; }
    public LocalDate getPlantingDate() { return plantingDate; }
    public LocalDate getExpectedEnd() { return expectedEnd; }
    public LocalDate getHarvestDate() { return harvestDate; }
    public Integer[] getStageDays() { return stageDays == null ? null : stageDays.clone(); }
    public Float getNormalYieldKgDa() { return normalYieldKgDa; }
    public Float getActualYieldKgDa() { return actualYieldKgDa; }
    public String getNotes() { return notes; }
    public Instant getCreatedAt() { return createdAt; }
}
