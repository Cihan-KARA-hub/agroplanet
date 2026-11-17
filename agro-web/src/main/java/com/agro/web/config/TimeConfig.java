package com.agro.web.config;

import java.time.Clock;
import java.time.ZoneId;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/** Time from a single source: it can be replaced with a fixed clock in tests. */
@Configuration
class TimeConfig {

    /** The fields are in Turkey; "today" is according to Turkish time. */
    static final ZoneId ZONE = ZoneId.of("Europe/Istanbul");

    @Bean
    Clock clock() {
        return Clock.system(ZONE);
    }
}
