package com.agro.web.irrigation;

import java.time.LocalDate;

import com.agro.web.field.IrrigationMethod;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

/** An irrigation applied to the field: a fact entered by the farmer. The water balance is replayed with these records. */
@Entity
@Table(name = "irrigation", schema = "app")
public class Irrigation {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "season_id", nullable = false, updatable = false)
    private Long seasonId;

    @Column(nullable = false)
    private LocalDate day;

    /** Gross water applied to the field; the net amount reaching the plant is computed with the method's efficiency. */
    @Column(name = "gross_mm", nullable = false)
    private Float grossMm;

    /** If empty, the field's irrigation method applies. */
    private IrrigationMethod method;

    private String note;

    protected Irrigation() {
        // JPA
    }

    public Irrigation(long seasonId) {
        this.seasonId = seasonId;
    }

    public void record(LocalDate day, float grossMm, IrrigationMethod method, String note) {
        this.day = day;
        this.grossMm = grossMm;
        this.method = method;
        this.note = note;
    }

    public Long getId() { return id; }
    public Long getSeasonId() { return seasonId; }
    public LocalDate getDay() { return day; }
    public Float getGrossMm() { return grossMm; }
    public IrrigationMethod getMethod() { return method; }
    public String getNote() { return note; }
}
