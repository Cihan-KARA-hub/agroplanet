package com.agro.web.field;

import com.agro.web.common.error.NotFoundException;
import com.agro.web.common.security.CurrentUser;

import org.springframework.stereotype.Component;

/**
 * The single place for ownership checks: only the owner can see a field. Another user's
 * field returns "not found" (its existence is not leaked). The season, irrigation and event services also
 * verify access from here.
 */
@Component
public class FieldAccess {

    private final FieldRepository fields;
    private final CurrentUser currentUser;

    public FieldAccess(FieldRepository fields, CurrentUser currentUser) {
        this.fields = fields;
        this.currentUser = currentUser;
    }

    public Field requireOwned(long fieldId) {
        return fields.findByIdAndOwnerId(fieldId, currentUser.id())
                .orElseThrow(() -> new NotFoundException("Tarla", fieldId));
    }

    public long currentUserId() {
        return currentUser.id();
    }
}
