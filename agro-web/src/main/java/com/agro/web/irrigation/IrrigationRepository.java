package com.agro.web.irrigation;

import java.util.List;

import org.springframework.data.jpa.repository.JpaRepository;

public interface IrrigationRepository extends JpaRepository<Irrigation, Long> {

    List<Irrigation> findBySeasonIdOrderByDayAsc(long seasonId);
}
