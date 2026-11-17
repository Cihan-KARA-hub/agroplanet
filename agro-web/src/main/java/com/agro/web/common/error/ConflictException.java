package com.agro.web.common.error;

/** İstek mevcut durumla çelişiyor (ör. sezonlar üst üste biniyor). HTTP 409. */
public class ConflictException extends RuntimeException {

    public ConflictException(String message) {
        super(message);
    }
}
