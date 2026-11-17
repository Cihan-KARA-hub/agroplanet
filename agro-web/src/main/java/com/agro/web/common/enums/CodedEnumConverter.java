package com.agro.web.common.enums;

import jakarta.persistence.AttributeConverter;

/** Converts {@link CodedEnum} fields to the text code in the database. */
public abstract class CodedEnumConverter<E extends Enum<E> & CodedEnum> implements AttributeConverter<E, String> {

    private final Class<E> type;

    protected CodedEnumConverter(Class<E> type) {
        this.type = type;
    }

    @Override
    public String convertToDatabaseColumn(E value) {
        return value == null ? null : value.code();
    }

    @Override
    public E convertToEntityAttribute(String code) {
        return CodedEnum.fromCode(type, code);
    }
}
