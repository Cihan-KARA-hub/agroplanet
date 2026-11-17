package com.agro.web.common.security;

/**
 * İsteği yapan kullanıcının kimliği. Servisler kimliğin nereden geldiğini bilmez;
 * kimlik doğrulama (Spring Security) eklendiğinde yalnızca bu arayüzün uygulaması değişir.
 */
public interface CurrentUser {

    long id();
}
