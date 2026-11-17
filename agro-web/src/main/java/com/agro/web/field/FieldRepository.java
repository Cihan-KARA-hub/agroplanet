package com.agro.web.field;

import java.util.List;
import java.util.Optional;

import org.springframework.data.jpa.repository.JpaRepository;

public interface FieldRepository extends JpaRepository<Field, Long> {

    List<Field> findByOwnerIdAndArchivedAtIsNullOrderByNameAsc(long ownerId);

    List<Field> findByOwnerIdOrderByNameAsc(long ownerId);

    Optional<Field> findByIdAndOwnerId(long id, long ownerId);
}
