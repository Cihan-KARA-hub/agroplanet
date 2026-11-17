#!/bin/bash
# Rollerin parolaları compose ortam değişkenlerinden (geliştirme varsayılanları compose.yaml'da).
set -eo pipefail   # (-u yok: betik entrypoint tarafından source edilebilir)
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
     -v owner="$AGRO_OWNER_PASSWORD" -v app="$AGRO_APP_PASSWORD" -v engine="$AGRO_ENGINE_PASSWORD" <<'SQL'
ALTER ROLE agro_owner  PASSWORD :'owner';
ALTER ROLE agro_app    PASSWORD :'app';
ALTER ROLE agro_engine PASSWORD :'engine';
SQL
