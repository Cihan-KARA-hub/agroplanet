package com.agro.web.asset;

import java.nio.file.Path;

import org.springframework.boot.context.properties.ConfigurationProperties;

/** Worker'ın görselleri yazdığı klasör (agro-engine'deki AGRO_ASSET_DIR ile aynı olmalı). */
@ConfigurationProperties(prefix = "agro.assets")
public record AssetProperties(Path dir) {
}
