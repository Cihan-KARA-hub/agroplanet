package com.agro.web.season;

import com.agro.web.common.enums.CodedEnum;
import com.agro.web.common.enums.CodedEnumConverter;
import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.annotation.JsonValue;

import jakarta.persistence.Converter;

/** Desteklenen ürünler. Kodlar agro-engine'deki CROPS anahtarlarıyla aynı. */
public enum Crop implements CodedEnum {
    SUNFLOWER("aycicegi"), MAIZE("misir"), ONION("sogan"), WHEAT("bugday"), BARLEY("arpa"), CANOLA("kanola");

    private final String code;

    Crop(String code) {
        this.code = code;
    }

    @Override
    @JsonValue
    public String code() {
        return code;
    }

    @JsonCreator
    public static Crop of(String code) {
        return CodedEnum.fromCode(Crop.class, code);
    }

    @Converter(autoApply = true)
    static class DbConverter extends CodedEnumConverter<Crop> {
        DbConverter() {
            super(Crop.class);
        }
    }
}
