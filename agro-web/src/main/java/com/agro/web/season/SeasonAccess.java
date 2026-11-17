package com.agro.web.season;

import com.agro.web.common.error.NotFoundException;
import com.agro.web.field.FieldAccess;

import org.springframework.stereotype.Component;

/** Sezona erişim: sezon, kullanıcının sahip olduğu bir tarlaya ait olmalı. */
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
            throw new NotFoundException("Sezon", seasonId);   // başkasının sezonu: var olduğu sızmasın
        }
        return s;
    }
}
