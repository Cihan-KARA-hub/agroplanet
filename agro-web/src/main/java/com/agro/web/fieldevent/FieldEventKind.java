package com.agro.web.fieldevent;

import com.agro.web.common.enums.CodedEnum;
import com.agro.web.common.enums.CodedEnumConverter;
import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.annotation.JsonValue;

import jakarta.persistence.Converter;

/** Things seen or done in the field. This is the "ground truth" compared against the model's detections. */
public enum FieldEventKind implements CodedEnum {
    HAIL("dolu"), FROST("don"), FLOOD("sel"), DROUGHT("kuraklik"), DISEASE("hastalik"), PEST("zararli"),
    SPRAYING("ilaclama"), FERTILIZING("gubreleme"), SOWING("ekim"), HARVEST("hasat"), TILLAGE("surum"),
    OTHER("diger");

    private final String code;

    FieldEventKind(String code) {
        this.code = code;
    }

    @Override
    @JsonValue
    public String code() {
        return code;
    }

    @JsonCreator
    public static FieldEventKind of(String code) {
        return CodedEnum.fromCode(FieldEventKind.class, code);
    }

    @Converter(autoApply = true)
    static class DbConverter extends CodedEnumConverter<FieldEventKind> {
        DbConverter() {
            super(FieldEventKind.class);
        }
    }
}
