package com.agro.web.field;

import com.agro.web.common.enums.CodedEnum;
import com.agro.web.common.enums.CodedEnumConverter;
import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.annotation.JsonValue;

import jakarta.persistence.Converter;

/** Soil texture (FAO-56 Table 19). The codes are the same as the SOILS keys in agro-engine. */
public enum SoilTexture implements CodedEnum {
    KUM("kum"), TINLI_KUM("tinli_kum"), KUMLU_TIN("kumlu_tin"), TIN("tin"), SILTLI_TIN("siltli_tin"),
    SILT("silt"), SILTLI_KILLI_TIN("siltli_killi_tin"), SILTLI_KIL("siltli_kil"), KIL("kil");

    private final String code;

    SoilTexture(String code) {
        this.code = code;
    }

    @Override
    @JsonValue
    public String code() {
        return code;
    }

    @JsonCreator
    public static SoilTexture of(String code) {
        return CodedEnum.fromCode(SoilTexture.class, code);
    }

    @Converter(autoApply = true)
    static class DbConverter extends CodedEnumConverter<SoilTexture> {
        DbConverter() {
            super(SoilTexture.class);
        }
    }
}
