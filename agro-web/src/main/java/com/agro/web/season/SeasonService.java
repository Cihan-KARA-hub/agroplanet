package com.agro.web.season;

import java.time.LocalDate;
import java.util.List;

import com.agro.web.common.error.ConflictException;
import com.agro.web.field.Field;
import com.agro.web.field.FieldAccess;
import com.agro.web.season.SeasonDtos.CreateSeasonRequest;
import com.agro.web.season.SeasonDtos.SeasonResponse;
import com.agro.web.season.SeasonDtos.UpdateSeasonRequest;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@Transactional(readOnly = true)
public class SeasonService {

    private static final long NEW = -1;

    private final SeasonRepository seasons;
    private final SeasonAccess access;
    private final FieldAccess fieldAccess;

    public SeasonService(SeasonRepository seasons, SeasonAccess access, FieldAccess fieldAccess) {
        this.seasons = seasons;
        this.access = access;
        this.fieldAccess = fieldAccess;
    }

    public List<SeasonResponse> listForField(long fieldId) {
        fieldAccess.requireOwned(fieldId);
        return seasons.findByFieldIdOrderByPlantingDateDesc(fieldId).stream().map(SeasonResponse::from).toList();
    }

    public SeasonResponse get(long id) {
        return SeasonResponse.from(access.requireOwned(id));
    }

    @Transactional
    public SeasonResponse create(long fieldId, CreateSeasonRequest req) {
        Field field = fieldAccess.requireOwned(fieldId);
        if (field.isArchived()) {
            throw new ConflictException("Arşivlenmiş tarlaya sezon eklenemez.");
        }
        ensureNoOverlap(fieldId, req.plantingDate(), end(req.harvestDate(), req.expectedEnd()), NEW);
        Season s = new Season(fieldId, req.crop(), req.plantingDate());
        s.reschedule(req.plantingDate(), req.expectedEnd(), req.harvestDate());
        s.setStageDays(toArray(req.stageDays()));
        s.setYields(req.normalYieldKgDa(), req.actualYieldKgDa());
        s.setNotes(req.notes());
        return SeasonResponse.from(seasons.saveAndFlush(s));
    }

    @Transactional
    public SeasonResponse update(long id, UpdateSeasonRequest req) {
        Season s = access.requireOwned(id);
        // the check is before the entity changes: if the query flushes the session, the change has not been written yet
        ensureNoOverlap(s.getFieldId(), req.plantingDate(), end(req.harvestDate(), req.expectedEnd()), id);
        s.reschedule(req.plantingDate(), req.expectedEnd(), req.harvestDate());
        s.setStageDays(toArray(req.stageDays()));
        s.setYields(req.normalYieldKgDa(), req.actualYieldKgDa());
        s.setNotes(req.notes());
        return SeasonResponse.from(seasons.saveAndFlush(s));
    }

    /**
     * Deletes the season. If an irrigation, field event or analysis result is attached, the database rejects it (409);
     * this prevents accidentally losing a season's history.
     */
    @Transactional
    public void delete(long id) {
        seasons.delete(access.requireOwned(id));
        seasons.flush();
    }

    private void ensureNoOverlap(long fieldId, LocalDate start, LocalDate end, long excludeId) {
        if (seasons.existsOverlapping(fieldId, start, end, excludeId)) {
            throw new ConflictException("Bu tarlada aynı dönemi kapsayan başka bir sezon var. "
                    + "Önceki sezonun hasat tarihini girdiğinden emin ol.");
        }
    }

    /** The end of the season: harvest, otherwise the expected end, otherwise open-ended (null). */
    private static LocalDate end(LocalDate harvest, LocalDate expectedEnd) {
        return harvest != null ? harvest : expectedEnd;
    }

    private static Integer[] toArray(List<Integer> stageDays) {
        return stageDays == null ? null : stageDays.toArray(Integer[]::new);
    }
}
