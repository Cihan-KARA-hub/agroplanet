package com.agro.web.common.enums;

import java.util.Arrays;

/**
 * An enum represented by a fixed code in the database and in JSON.
 * The codes are exactly the same as the CHECK constraints in the database (e.g. {@code "kumlu_tin"}).
 */
public interface CodedEnum {

    String code();

    static <E extends Enum<E> & CodedEnum> E fromCode(Class<E> type, String code) {
        if (code == null) {
            return null;
        }
        return Arrays.stream(type.getEnumConstants())
                .filter(e -> e.code().equals(code))
                .findFirst()
                .orElseThrow(() -> new IllegalArgumentException(
                        "Geçersiz " + type.getSimpleName() + " değeri: " + code));
    }
}
