package com.agro.web.common.error;

/** Alan doğrulamasının (Bean Validation) yakalayamadığı iş kuralı ihlali. HTTP 400. */
public class ValidationException extends RuntimeException {

    public ValidationException(String message) {
        super(message);
    }
}
