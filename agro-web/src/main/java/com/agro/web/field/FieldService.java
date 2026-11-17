package com.agro.web.field;

import java.time.Clock;
import java.util.List;

import com.agro.web.common.error.ValidationException;
import com.agro.web.common.geo.GeoJsonCodec;
import com.agro.web.field.FieldDtos.CreateFieldRequest;
import com.agro.web.field.FieldDtos.FieldResponse;
import com.agro.web.field.FieldDtos.UpdateFieldRequest;

import org.locationtech.jts.geom.MultiPolygon;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@Transactional(readOnly = true)
public class FieldService {

    /** Elle çizimde yanlışlıkla koca bir ilçeyi işaretlemeyi önler (~5.000 dönüm). */
    private static final double MAX_AREA_DEG2 = 0.0006;

    private final FieldRepository fields;
    private final FieldAccess access;
    private final Clock clock;

    public FieldService(FieldRepository fields, FieldAccess access, Clock clock) {
        this.fields = fields;
        this.access = access;
        this.clock = clock;
    }

    public List<FieldResponse> list(boolean includeArchived) {
        long owner = access.currentUserId();
        List<Field> found = includeArchived
                ? fields.findByOwnerIdOrderByNameAsc(owner)
                : fields.findByOwnerIdAndArchivedAtIsNullOrderByNameAsc(owner);
        return found.stream().map(FieldResponse::from).toList();
    }

    public FieldResponse get(long id) {
        return FieldResponse.from(access.requireOwned(id));
    }

    @Transactional
    public FieldResponse create(CreateFieldRequest req) {
        Field f = new Field(access.currentUserId(), req.name().trim(), boundary(req),
                req.soilTexture(), req.irrigationMethod());
        return FieldResponse.from(fields.saveAndFlush(f));   // flush: alan ve merkez veritabanında hesaplanır
    }

    @Transactional
    public FieldResponse update(long id, UpdateFieldRequest req) {
        Field f = access.requireOwned(id);
        if (req.name() != null) {
            f.rename(req.name().trim());
        }
        if (req.geometry() != null) {
            f.redraw(checked(GeoJsonCodec.toMultiPolygon(req.geometry())));
        }
        if (req.soilTexture() != null) {
            f.setSoilTexture(req.soilTexture());
        }
        if (req.irrigationMethod() != null) {
            f.setIrrigationMethod(req.irrigationMethod());
        }
        return FieldResponse.from(fields.saveAndFlush(f));
    }

    /** Silme yerine arşiv: analiz sonuçları tarlaya bağlı ve geçmiş sezonlar korunmalı. */
    @Transactional
    public void archive(long id) {
        access.requireOwned(id).archive(clock.instant());
    }

    private static MultiPolygon boundary(CreateFieldRequest req) {
        return checked(GeoJsonCodec.toMultiPolygon(req.geometry()));
    }

    private static MultiPolygon checked(MultiPolygon mp) {
        if (mp.getArea() > MAX_AREA_DEG2) {
            throw new ValidationException("Tarla sınırı çok büyük; doğru alanı çizdiğinden emin ol.");
        }
        return mp;
    }
}
