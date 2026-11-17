package com.agro.web.common.enums;

import java.util.Arrays;

/**
 * Veritabanında ve JSON'da sabit bir kodla temsil edilen enum.
 * Kodlar veritabanındaki CHECK kısıtlarıyla birebir aynıdır (ör. {@code "kumlu_tin"}).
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
