package com.agro.web.fieldevent;

import java.time.LocalDate;
import java.util.List;

import org.springframework.data.jpa.repository.JpaRepository;

public interface FieldEventRepository extends JpaRepository<FieldEvent, Long> {

    List<FieldEvent> findByFieldIdAndDayBetweenOrderByDayAsc(long fieldId, LocalDate from, LocalDate to);
}
