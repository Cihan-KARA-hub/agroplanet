package com.agro.web.fieldevent;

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
import org.hibernate.generator.EventType;

@Entity
@Table(name = "field_event", schema = "app")
public class FieldEvent {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "field_id", nullable = false, updatable = false)
    private Long fieldId;

    @Column(name = "season_id")
    private Long seasonId;

    @Column(nullable = false)
    private LocalDate day;

    @Column(name = "day_end")
    private LocalDate dayEnd;

    @Column(nullable = false)
    private FieldEventKind kind;

    private String detail;
    private String product;
    private Short severity;
    private String note;

    @Generated(event = EventType.INSERT)
    @Column(name = "created_at", insertable = false, updatable = false)
    private Instant createdAt;

    protected FieldEvent() {
        // JPA
    }

    public FieldEvent(long fieldId) {
        this.fieldId = fieldId;
    }

    public void describe(FieldEventKind kind, LocalDate day, LocalDate dayEnd, Long seasonId,
                         String detail, String product, Short severity, String note) {
        if (dayEnd != null && dayEnd.isBefore(day)) {
            throw new ValidationException("Bitiş günü başlangıçtan önce olamaz.");
        }
        this.kind = kind;
        this.day = day;
        this.dayEnd = dayEnd;
        this.seasonId = seasonId;
        this.detail = detail;
        this.product = product;
        this.severity = severity;
        this.note = note;
    }

    public Long getId() { return id; }
    public Long getFieldId() { return fieldId; }
    public Long getSeasonId() { return seasonId; }
    public LocalDate getDay() { return day; }
    public LocalDate getDayEnd() { return dayEnd; }
    public FieldEventKind getKind() { return kind; }
    public String getDetail() { return detail; }
    public String getProduct() { return product; }
    public Short getSeverity() { return severity; }
    public String getNote() { return note; }
    public Instant getCreatedAt() { return createdAt; }
}
