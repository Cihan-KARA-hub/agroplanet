package com.agro.web.common.error;

/** The requested record does not exist or does not belong to the user (its existence is not leaked: both are 404). */
public class NotFoundException extends RuntimeException {

    public NotFoundException(String resource, long id) {
        super(resource + " bulunamadı: " + id);
    }
}
