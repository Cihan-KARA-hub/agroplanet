package com.agro.web.common.error;

/** The request conflicts with the current state (e.g. seasons overlap). HTTP 409. */
public class ConflictException extends RuntimeException {

    public ConflictException(String message) {
        super(message);
    }
}
