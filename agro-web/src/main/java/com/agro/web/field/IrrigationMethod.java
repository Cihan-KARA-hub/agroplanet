package com.agro.web.field;

import com.agro.web.common.enums.CodedEnum;
import com.agro.web.common.enums.CodedEnumConverter;
import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.annotation.JsonValue;

import jakarta.persistence.Converter;

/** Irrigation method. {@link #NONE} is only for a field (rain-fed farming); it cannot be the method of an irrigation record. */
public enum IrrigationMethod implements CodedEnum {
    DRIP("damla"), SPRINKLER("yagmurlama"), FLOOD("salma"), NONE("yok");

    private final String code;

    IrrigationMethod(String code) {
        this.code = code;
    }

    @Override
    @JsonValue
    public String code() {
        return code;
    }

    @JsonCreator
    public static IrrigationMethod of(String code) {
        return CodedEnum.fromCode(IrrigationMethod.class, code);
    }

    @Converter(autoApply = true)
    static class DbConverter extends CodedEnumConverter<IrrigationMethod> {
        DbConverter() {
            super(IrrigationMethod.class);
        }
    }
}
