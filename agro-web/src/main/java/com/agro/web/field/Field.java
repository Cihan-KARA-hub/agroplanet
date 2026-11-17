package com.agro.web.field;

import java.time.Instant;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

import org.hibernate.annotations.Generated;
import org.hibernate.generator.EventType;
import org.locationtech.jts.geom.MultiPolygon;
import org.locationtech.jts.geom.Point;

/** A field. The area and centre point are computed from the geometry in the database (generated column). */
@Entity
@Table(name = "field", schema = "app")
public class Field {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "owner_id", nullable = false, updatable = false)
    private Long ownerId;

    @Column(nullable = false)
    private String name;

    @Column(nullable = false, columnDefinition = "geometry(MultiPolygon,4326)")
    private MultiPolygon geom;

    @Generated(event = {EventType.INSERT, EventType.UPDATE})
    @Column(name = "area_m2", insertable = false, updatable = false)
    private Double areaM2;

    @Generated(event = {EventType.INSERT, EventType.UPDATE})
    @Column(insertable = false, updatable = false, columnDefinition = "geometry(Point,4326)")
    private Point centroid;

    @Column(name = "soil_texture")
    private SoilTexture soilTexture;

    @Column(name = "irrigation_method")
    private IrrigationMethod irrigationMethod;

    @Generated(event = EventType.INSERT)
    @Column(name = "created_at", insertable = false, updatable = false)
    private Instant createdAt;

    @Column(name = "archived_at")
    private Instant archivedAt;

    protected Field() {
        // JPA
    }

    public Field(long ownerId, String name, MultiPolygon geom, SoilTexture soilTexture,
                 IrrigationMethod irrigationMethod) {
        this.ownerId = ownerId;
        this.name = name;
        this.geom = geom;
        this.soilTexture = soilTexture;
        this.irrigationMethod = irrigationMethod;
    }

    public void rename(String name) {
        this.name = name;
    }

    public void redraw(MultiPolygon geom) {
        this.geom = geom;
    }

    public void setSoilTexture(SoilTexture soilTexture) {
        this.soilTexture = soilTexture;
    }

    public void setIrrigationMethod(IrrigationMethod irrigationMethod) {
        this.irrigationMethod = irrigationMethod;
    }

    /** An archived field does not appear in lists and is not processed by the worker; data is not deleted. */
    public void archive(Instant when) {
        if (archivedAt == null) {
            archivedAt = when;
        }
    }

    public boolean isArchived() {
        return archivedAt != null;
    }

    public Long getId() { return id; }
    public Long getOwnerId() { return ownerId; }
    public String getName() { return name; }
    public MultiPolygon getGeom() { return geom; }
    public Double getAreaM2() { return areaM2; }
    public Point getCentroid() { return centroid; }
    public SoilTexture getSoilTexture() { return soilTexture; }
    public IrrigationMethod getIrrigationMethod() { return irrigationMethod; }
    public Instant getCreatedAt() { return createdAt; }
    public Instant getArchivedAt() { return archivedAt; }
}
