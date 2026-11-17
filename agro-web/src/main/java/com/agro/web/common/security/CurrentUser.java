package com.agro.web.common.security;

/**
 * The identity of the user making the request. Services do not know where the identity comes from;
 * when authentication (Spring Security) is added only the implementation of this interface changes.
 */
public interface CurrentUser {

    long id();
}
