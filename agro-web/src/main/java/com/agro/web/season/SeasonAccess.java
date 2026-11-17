package com.agro.web.season;

import com.agro.web.common.error.NotFoundException;
import com.agro.web.field.FieldAccess;

import org.springframework.stereotype.Component;

/** Access to a season: the season must belong to a field the user owns. */
@Component
public class SeasonAccess {

    private final SeasonRepository seasons;
    private final FieldAccess fieldAccess;

    public SeasonAccess(SeasonRepository seasons, FieldAccess fieldAccess) {
        this.seasons = seasons;
        this.fieldAccess = fieldAccess;
    }

    public Season requireOwned(long seasonId) {
        Season s = seasons.findById(seasonId).orElseThrow(() -> new NotFoundException("Sezon", seasonId));
        try {
            fieldAccess.requireOwned(s.getFieldId());
        } catch (NotFoundException e) {
            throw new NotFoundException("Sezon", seasonId);   // someone else's season: its existence must not leak
        }
        return s;
    }
}
