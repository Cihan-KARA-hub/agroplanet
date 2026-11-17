package com.agro.web.common.error;

/** A business rule violation that field validation (Bean Validation) could not catch. HTTP 400. */
public class ValidationException extends RuntimeException {

    public ValidationException(String message) {
        super(message);
    }
}
