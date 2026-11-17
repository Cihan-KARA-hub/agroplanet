package com.agro.web.common.error;

/** There are no credentials in the request. HTTP 401. */
public class UnauthorizedException extends RuntimeException {

    public UnauthorizedException(String message) {
        super(message);
    }
}
