package com.agro.web.common.security;

import com.agro.web.common.error.UnauthorizedException;

import jakarta.servlet.http.HttpServletRequest;

import org.springframework.stereotype.Component;

/**
 * GEÇİCİ, yalnızca geliştirme için: kullanıcıyı {@code X-User-Id} başlığından okur.
 * Kimlik doğrulama yok; canlıya çıkmadan önce Spring Security ile değiştirilecek.
 */
@Component
class HeaderCurrentUser implements CurrentUser {

    static final String HEADER = "X-User-Id";

    private final HttpServletRequest request;   // istek kapsamlı vekil (proxy) enjekte edilir

    HeaderCurrentUser(HttpServletRequest request) {
        this.request = request;
    }

    @Override
    public long id() {
        String value = request.getHeader(HEADER);
        if (value == null || value.isBlank()) {
            throw new UnauthorizedException(HEADER + " başlığı gerekli.");
        }
        try {
            return Long.parseLong(value.trim());
        } catch (NumberFormatException e) {
            throw new UnauthorizedException(HEADER + " sayı olmalı.");
        }
    }
}
