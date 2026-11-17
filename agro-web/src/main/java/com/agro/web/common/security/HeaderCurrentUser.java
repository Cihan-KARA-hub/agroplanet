package com.agro.web.common.security;

import com.agro.web.common.error.UnauthorizedException;

import jakarta.servlet.http.HttpServletRequest;

import org.springframework.stereotype.Component;

/**
 * TEMPORARY, for development only: reads the user from the {@code X-User-Id} header.
 * There is no authentication; it will be replaced with Spring Security before going live.
 */
@Component
class HeaderCurrentUser implements CurrentUser {

    static final String HEADER = "X-User-Id";

    private final HttpServletRequest request;   // a request-scoped proxy is injected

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
