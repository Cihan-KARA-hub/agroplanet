package com.agro.web.common.error;

/** İstekte kimlik bilgisi yok. HTTP 401. */
public class UnauthorizedException extends RuntimeException {

    public UnauthorizedException(String message) {
        super(message);
    }
}
