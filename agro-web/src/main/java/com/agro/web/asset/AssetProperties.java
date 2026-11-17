package com.agro.web.asset;

import java.nio.file.Path;

import org.springframework.boot.context.properties.ConfigurationProperties;

/** The folder the worker writes images to (must be the same as AGRO_ASSET_DIR in agro-engine). */
@ConfigurationProperties(prefix = "agro.assets")
public record AssetProperties(Path dir) {
}
