package com.agro.web.config;

import java.time.Clock;
import java.time.ZoneId;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/** Zaman tek kaynaktan: testlerde sabit bir saatle değiştirilebilir. */
@Configuration
class TimeConfig {

    /** Tarlalar Türkiye'de; "bugün" Türkiye saatine göre. */
    static final ZoneId ZONE = ZoneId.of("Europe/Istanbul");

    @Bean
    Clock clock() {
        return Clock.system(ZONE);
    }
}
