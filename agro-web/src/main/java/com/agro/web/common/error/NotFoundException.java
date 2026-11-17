package com.agro.web.common.error;

/** İstenen kayıt yok ya da kullanıcıya ait değil (varlığı sızdırılmaz: ikisi de 404). */
public class NotFoundException extends RuntimeException {

    public NotFoundException(String resource, long id) {
        super(resource + " bulunamadı: " + id);
    }
}
