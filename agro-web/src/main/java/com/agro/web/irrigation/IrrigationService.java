package com.agro.web.irrigation;

import java.util.List;

import com.agro.web.common.error.NotFoundException;
import com.agro.web.common.error.ValidationException;
import com.agro.web.field.IrrigationMethod;
import com.agro.web.irrigation.IrrigationDtos.IrrigationRequest;
import com.agro.web.irrigation.IrrigationDtos.IrrigationResponse;
import com.agro.web.season.Season;
import com.agro.web.season.SeasonAccess;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@Transactional(readOnly = true)
public class IrrigationService {

    private final IrrigationRepository irrigations;
    private final SeasonAccess seasonAccess;

    public IrrigationService(IrrigationRepository irrigations, SeasonAccess seasonAccess) {
        this.irrigations = irrigations;
        this.seasonAccess = seasonAccess;
    }

    public List<IrrigationResponse> listForSeason(long seasonId) {
        seasonAccess.requireOwned(seasonId);
        return irrigations.findBySeasonIdOrderByDayAsc(seasonId).stream().map(IrrigationResponse::from).toList();
    }

    @Transactional
    public IrrigationResponse create(long seasonId, IrrigationRequest req) {
        Season season = seasonAccess.requireOwned(seasonId);
        Irrigation i = new Irrigation(seasonId);
        apply(i, season, req);
        return IrrigationResponse.from(irrigations.saveAndFlush(i));
    }

    @Transactional
    public IrrigationResponse update(long id, IrrigationRequest req) {
        Irrigation i = requireOwned(id);
        apply(i, seasonAccess.requireOwned(i.getSeasonId()), req);
        return IrrigationResponse.from(irrigations.saveAndFlush(i));
    }

    @Transactional
    public void delete(long id) {
        irrigations.delete(requireOwned(id));
    }

    private Irrigation requireOwned(long id) {
        Irrigation i = irrigations.findById(id).orElseThrow(() -> new NotFoundException("Sulama", id));
        try {
            seasonAccess.requireOwned(i.getSeasonId());
        } catch (NotFoundException e) {
            throw new NotFoundException("Sulama", id);
        }
        return i;
    }

    private static void apply(Irrigation i, Season season, IrrigationRequest req) {
        if (!season.covers(req.day())) {
            throw new ValidationException("Sulama tarihi sezonun içinde olmalı (ekim "
                    + season.getPlantingDate() + (season.endOrNull() == null ? ", açık sezon)." : " – " + season.endOrNull() + ")."));
        }
        if (req.method() == IrrigationMethod.NONE) {
            throw new ValidationException("Bir sulama kaydının yöntemi 'yok' olamaz.");
        }
        i.record(req.day(), req.grossMm(), req.method(), req.note());
    }
}
