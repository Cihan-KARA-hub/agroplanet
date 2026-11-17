package com.agro.web.season;

import java.time.LocalDate;
import java.util.List;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface SeasonRepository extends JpaRepository<Season, Long> {

    List<Season> findByFieldIdOrderByPlantingDateDesc(long fieldId);

    /**
     * Veritabanındaki exclusion constraint ile aynı kural: [ekim, bitiş] aralıkları
     * kesişen başka sezon var mı. Bitiş yoksa sezon açık uçludur.
     */
    @Query(value = """
            SELECT EXISTS (
                SELECT 1 FROM app.season s
                 WHERE s.field_id = :fieldId
                   AND s.id <> :excludeId
                   AND daterange(s.planting_date, coalesce(s.harvest_date, s.expected_end, 'infinity'::date), '[]')
                    && daterange(:start, coalesce(:end, 'infinity'::date), '[]'))
            """, nativeQuery = true)
    boolean existsOverlapping(@Param("fieldId") long fieldId, @Param("start") LocalDate start,
                              @Param("end") LocalDate end, @Param("excludeId") long excludeId);
}
