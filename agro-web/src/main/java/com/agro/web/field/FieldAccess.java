package com.agro.web.field;

import com.agro.web.common.error.NotFoundException;
import com.agro.web.common.security.CurrentUser;

import org.springframework.stereotype.Component;

/**
 * Sahiplik kontrolünün tek yeri: tarlayı yalnızca sahibi görebilir. Başka kullanıcının
 * tarlası "bulunamadı" döner (varlığı sızdırılmaz). Sezon, sulama ve olay servisleri de
 * erişimi buradan doğrular.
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
