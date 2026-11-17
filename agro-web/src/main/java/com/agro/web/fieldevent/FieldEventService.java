package com.agro.web.fieldevent;

import java.time.LocalDate;
import java.util.List;

import com.agro.web.common.error.NotFoundException;
import com.agro.web.common.error.ValidationException;
import com.agro.web.fieldevent.FieldEventDtos.FieldEventRequest;
import com.agro.web.fieldevent.FieldEventDtos.FieldEventResponse;
import com.agro.web.field.FieldAccess;
import com.agro.web.season.Season;
import com.agro.web.season.SeasonAccess;
import com.agro.web.season.SeasonRepository;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@Transactional(readOnly = true)
public class FieldEventService {

    /** The bounds used when no filter is given (LocalDate.MIN/MAX are outside PostgreSQL's date range). */
    private static final LocalDate EARLIEST = LocalDate.of(1900, 1, 1);
    private static final LocalDate LATEST = LocalDate.of(2999, 12, 31);

    private final FieldEventRepository events;
    private final FieldAccess fieldAccess;
    private final SeasonAccess seasonAccess;
    private final SeasonRepository seasons;

    public FieldEventService(FieldEventRepository events, FieldAccess fieldAccess, SeasonAccess seasonAccess,
                             SeasonRepository seasons) {
        this.events = events;
        this.fieldAccess = fieldAccess;
        this.seasonAccess = seasonAccess;
        this.seasons = seasons;
    }

    public List<FieldEventResponse> listForField(long fieldId, LocalDate from, LocalDate to) {
        fieldAccess.requireOwned(fieldId);
        LocalDate start = from != null ? from : EARLIEST;
        LocalDate end = to != null ? to : LATEST;
        if (start.isAfter(end)) {
            throw new ValidationException("'from' tarihi 'to' tarihinden sonra olamaz.");
        }
        return events.findByFieldIdAndDayBetweenOrderByDayAsc(fieldId, start, end).stream()
                .map(FieldEventResponse::from).toList();
    }

    @Transactional
    public FieldEventResponse create(long fieldId, FieldEventRequest req) {
        fieldAccess.requireOwned(fieldId);
        FieldEvent e = new FieldEvent(fieldId);
        apply(e, req);
        return FieldEventResponse.from(events.saveAndFlush(e));
    }

    @Transactional
    public FieldEventResponse update(long id, FieldEventRequest req) {
        FieldEvent e = requireOwned(id);
        apply(e, req);
        return FieldEventResponse.from(events.saveAndFlush(e));
    }

    @Transactional
    public void delete(long id) {
        events.delete(requireOwned(id));
    }

    private FieldEvent requireOwned(long id) {
        FieldEvent e = events.findById(id).orElseThrow(() -> new NotFoundException("Olay", id));
        try {
            fieldAccess.requireOwned(e.getFieldId());
        } catch (NotFoundException ex) {
            throw new NotFoundException("Olay", id);
        }
        return e;
    }

    private void apply(FieldEvent e, FieldEventRequest req) {
        e.describe(req.kind(), req.day(), req.dayEnd(), resolveSeason(e.getFieldId(), req),
                req.detail(), req.product(), req.severity(), req.note());
    }

    /** The given season must belong to the same field; if not given, the season covering the event day is found. */
    private Long resolveSeason(long fieldId, FieldEventRequest req) {
        if (req.seasonId() != null) {
            Season s = seasonAccess.requireOwned(req.seasonId());
            if (s.getFieldId() != fieldId) {
                throw new ValidationException("Sezon bu tarlaya ait değil.");
            }
            return s.getId();
        }
        return seasons.findByFieldIdOrderByPlantingDateDesc(fieldId).stream()
                .filter(s -> s.covers(req.day()))
                .map(Season::getId)
                .findFirst()
                .orElse(null);
    }
}
