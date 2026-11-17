-- agro-engine veritabanı şeması (taslak v1)
--
-- İki şema, iki sahip:
--   app     Spring Boot yazar, Python yalnızca okur: kullanıcı, tarla, sezon, sulama, saha olayları
--   engine  Python worker yazar, Spring yalnızca okur: hava, uydu/radar gözlemleri, analiz sonuçları
-- Sahiplik veritabanı rolleriyle zorlanır (dosyanın sonu). Her modül kendi şemasının
-- migration'larını yönetir.
--
-- Kurallar:
--   * Gün = date, an = timestamptz. Birim sütun adında: _mm, _db, _c, _m2, _kg_da.
--   * Sabit değer kümeleri PostgreSQL enum değil text + CHECK: yeni değer eklemek tek satır.
--   * engine tablolarının hepsi doğal anahtarlı: worker aynı günü iki kez çalıştırırsa
--     upsert (INSERT ... ON CONFLICT DO UPDATE) aynı satırı günceller, çift kayıt olmaz.

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS btree_gist;   -- sezon çakışma kısıtı için

CREATE SCHEMA IF NOT EXISTS app;
CREATE SCHEMA IF NOT EXISTS engine;

-- ============================================================== app (Spring)

CREATE TABLE app.app_user (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email       text NOT NULL UNIQUE,
    full_name   text NOT NULL,
    phone       text,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE app.field (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    owner_id          bigint NOT NULL REFERENCES app.app_user (id),
    name              text NOT NULL,
    geom              geometry(MultiPolygon, 4326) NOT NULL,
    area_m2           double precision GENERATED ALWAYS AS (ST_Area(geom::geography)) STORED,
    centroid          geometry(Point, 4326) GENERATED ALWAYS AS (ST_PointOnSurface(geom)) STORED,
    -- boşsa worker varsayılanı kullanır; ileride SoilGrids'ten doldurulabilir
    soil_texture      text CHECK (soil_texture IN ('kum', 'tinli_kum', 'kumlu_tin', 'tin', 'siltli_tin',
                                                   'silt', 'siltli_killi_tin', 'siltli_kil', 'kil')),
    irrigation_method text CHECK (irrigation_method IN ('damla', 'yagmurlama', 'salma', 'yok')),
    created_at        timestamptz NOT NULL DEFAULT now(),
    archived_at       timestamptz,                    -- arşivlenen tarla işlenmez
    CONSTRAINT field_geom_valid CHECK (ST_IsValid(geom))
);
CREATE INDEX field_geom_gix ON app.field USING gist (geom);
CREATE INDEX field_owner_ix ON app.field (owner_id);

-- Bir tarlanın bir ekim dönemi. Su dengesi, öneri ve hastalık riski sezona bağlıdır.
CREATE TABLE app.season (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    field_id            bigint NOT NULL REFERENCES app.field (id),
    crop                text NOT NULL CHECK (crop IN ('aycicegi', 'misir', 'sogan', 'bugday', 'arpa')),
    planting_date       date NOT NULL,
    expected_end        date,                         -- boşsa ürünün varsayılan sezon uzunluğu
    harvest_date        date,
    stage_days          int[] CHECK (stage_days IS NULL OR cardinality(stage_days) = 4),
    normal_yield_kg_da  real,
    actual_yield_kg_da  real,
    notes               text,
    created_at          timestamptz NOT NULL DEFAULT now(),
    CHECK (harvest_date IS NULL OR harvest_date >= planting_date),
    -- aynı tarlada iki sezon üst üste binemez
    EXCLUDE USING gist (field_id WITH =,
        daterange(planting_date, coalesce(harvest_date, expected_end, 'infinity'::date), '[]') WITH &&)
);

-- Tarlaya verilen sulama (çiftçinin girdiği gerçek).
CREATE TABLE app.irrigation (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    season_id   bigint NOT NULL REFERENCES app.season (id),
    day         date NOT NULL,
    gross_mm    real NOT NULL CHECK (gross_mm > 0),
    method      text CHECK (method IN ('damla', 'yagmurlama', 'salma')),  -- boşsa tarlanın yöntemi
    note        text
);
CREATE INDEX irrigation_season_ix ON app.irrigation (season_id, day);

-- Sahada görülen ya da yapılan her şey: dolu, hastalık, ilaçlama, hasat...
-- Modeli kalibre etmek ve ileride öğrenen sınıflandırıcıyı eğitmek için etiket kaynağı.
CREATE TABLE app.field_event (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    field_id    bigint NOT NULL REFERENCES app.field (id),
    season_id   bigint REFERENCES app.season (id),
    day         date NOT NULL,
    day_end     date,
    kind        text NOT NULL CHECK (kind IN ('dolu', 'don', 'sel', 'kuraklik', 'hastalik', 'zararli',
                                              'ilaclama', 'gubreleme', 'ekim', 'hasat', 'surum', 'diger')),
    detail      text,                                 -- ör. "sarı pas", "hububat sülüğü"
    product     text,                                 -- ilaç / gübre adı
    severity    smallint CHECK (severity BETWEEN 1 AND 5),
    note        text,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX field_event_field_ix ON app.field_event (field_id, day);

-- ============================================================== engine (Python)

-- Worker'ın her tarla için nereye kadar geldiği: sonraki çalıştırma buradan devam eder.
CREATE TABLE engine.sync_state (
    field_id        bigint PRIMARY KEY REFERENCES app.field (id),
    optical_until   date,          -- bu güne kadarki Sentinel-2 sahneleri arandı ve işlendi
    radar_until     date,
    weather_until   date,
    backfilled_at   timestamptz,   -- ilk sezon indirmesi bitti
    updated_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE engine.run (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    started_at      timestamptz NOT NULL DEFAULT now(),
    finished_at     timestamptz,
    status          text NOT NULL CHECK (status IN ('running', 'ok', 'partial', 'failed')),
    engine_version  text NOT NULL
);

-- Spring raporu buna bakarak hazırlar: bugün bu tarla için ne tazelendi, ne başarısız oldu.
CREATE TABLE engine.run_field (
    run_id       bigint NOT NULL REFERENCES engine.run (id),
    field_id     bigint NOT NULL REFERENCES app.field (id),
    status       text NOT NULL CHECK (status IN ('running', 'ok', 'partial', 'failed', 'skipped')),
    steps        jsonb NOT NULL DEFAULT '{}',   -- {"weather":"ok","optical":"ok","radar":"failed"}
    error        text,
    started_at   timestamptz NOT NULL DEFAULT now(),
    finished_at  timestamptz,
    PRIMARY KEY (run_id, field_id)
);
CREATE INDEX run_field_field_ix ON engine.run_field (field_id, started_at DESC);

-- Gerçekleşen hava (arşiv).
CREATE TABLE engine.weather_daily (
    field_id    bigint NOT NULL REFERENCES app.field (id),
    day         date NOT NULL,
    tmin_c      real,
    tmax_c      real,
    precip_mm   real NOT NULL,
    et0_mm      real NOT NULL,
    rs_mj       real,
    fetched_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (field_id, day)
);

-- Tahminler yayın günüyle birlikte saklanır: eski tahminler silinmez, böylece
-- "tahmin ne dedi, ne oldu" karşılaştırılabilir ve erteleme kararlarının isabeti ölçülür.
CREATE TABLE engine.forecast_daily (
    field_id    bigint NOT NULL REFERENCES app.field (id),
    issued_on   date NOT NULL,
    day         date NOT NULL,
    tmin_c      real,
    tmax_c      real,
    precip_mm   real NOT NULL,
    et0_mm      real NOT NULL,
    rs_mj       real,
    fetched_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (field_id, issued_on, day),
    CHECK (day >= issued_on)
);

-- Sentinel-2: optical.series.Observation'ın birebir karşılığı. Bulutlu ya da puslu
-- tarihler de satır olarak yazılır (indeksler NULL), böylece "o gün geçiş vardı ama
-- görülemedi" bilgisi kaybolmaz.
CREATE TABLE engine.optical_obs (
    field_id        bigint NOT NULL REFERENCES app.field (id),
    day             date NOT NULL,
    valid_frac      real NOT NULL,
    ndvi            real,
    ndmi            real,
    ndvi_p10        real,
    ndvi_p90        real,
    ndre            real,
    ndre_p10        real,
    ndre_p90        real,
    blue            real,
    aot             real,
    hazy            boolean NOT NULL DEFAULT false,
    note            text,
    engine_version  text NOT NULL,
    computed_at     timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (field_id, day)
);

-- Sentinel-1: aynı gün iki yörüngeden geçiş olabilir.
CREATE TABLE engine.radar_obs (
    field_id        bigint NOT NULL REFERENCES app.field (id),
    day             date NOT NULL,
    orbit           text NOT NULL,              -- 'asc14', 'des94'
    vv_db           real NOT NULL,
    vh_db           real NOT NULL,
    vh_vv_db        real NOT NULL,
    vv_anomaly_db   real,                       -- aynı yörüngenin mevsimsel seviyesinden sapma
    pixels          int NOT NULL,
    engine_version  text NOT NULL,
    computed_at     timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (field_id, day, orbit)
);

-- Modelin bulduğu olaylar: NDVI düşüşü, radar ıslanması. Saha olaylarından (app.field_event)
-- ayrı tutulur: biri modelin iddiası, diğeri gerçek. İkisinin karşılaştırması isabet ölçüsüdür.
CREATE TABLE engine.detection (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    field_id        bigint NOT NULL REFERENCES app.field (id),
    season_id       bigint REFERENCES app.season (id),
    kind            text NOT NULL CHECK (kind IN ('ndvi_drop', 'wet')),
    subtype         text NOT NULL,   -- ndvi_drop: DropKind kodu; wet: 'yagmur' | 'sulama_adayi' | 'islanma'
    day_from        date NOT NULL,
    day_to          date NOT NULL,
    magnitude       real,            -- ndvi_drop: NDVI farkı; wet: dB sapması
    patchy          boolean,
    details         jsonb NOT NULL DEFAULT '{}',
    engine_version  text NOT NULL,
    detected_at     timestamptz NOT NULL DEFAULT now(),
    UNIQUE (field_id, kind, day_from, day_to)   -- yeni veriyle sınıf değişirse aynı satır güncellenir
);
CREATE INDEX detection_field_ix ON engine.detection (field_id, day_to DESC);

-- Su dengesi, sezonun her günü için (gerçek sulamalarla).
CREATE TABLE engine.water_balance_daily (
    season_id       bigint NOT NULL REFERENCES app.season (id),
    day             date NOT NULL,
    dap             int NOT NULL,
    kc              real NOT NULL,
    kc_source       text NOT NULL CHECK (kc_source IN ('tablo', 'uydu')),
    zr_m            real NOT NULL,
    et0_mm          real NOT NULL,
    etc_mm          real NOT NULL,
    etc_adj_mm      real NOT NULL,
    p_eff_mm        real NOT NULL,
    irrigation_mm   real NOT NULL,
    dp_mm           real NOT NULL,
    dr_mm           real NOT NULL,
    raw_mm          real NOT NULL,
    taw_mm          real NOT NULL,
    ks              real NOT NULL,
    engine_version  text NOT NULL,
    PRIMARY KEY (season_id, day)
);

-- Günün sulama önerisi. Metin değil kod + sayılar: cümleyi Spring kurar
-- (dil, web / WhatsApp biçimi sunum katmanının işi).
CREATE TABLE engine.recommendation (
    season_id         bigint NOT NULL REFERENCES app.season (id),
    issued_on         date NOT NULL,
    action            text NOT NULL CHECK (action IN ('sula', 'bekle', 'sezon_disi', 'kesildi')),
    reason            text NOT NULL CHECK (reason IN ('stres', 'yaklasan_stres', 'yagmur_bekleniyor',
                                                      'gerek_yok', 'sezon_disi', 'kesildi')),
    target_day        date,           -- sulanacak gün
    net_mm            real,
    gross_mm          real,
    dr_mm             real NOT NULL,
    raw_mm            real NOT NULL,
    taw_mm            real NOT NULL,
    expected_rain_mm  real,
    engine_version    text NOT NULL,
    computed_at       timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (season_id, issued_on)
);

CREATE TABLE engine.disease_risk_daily (
    season_id    bigint NOT NULL REFERENCES app.season (id),
    disease      text NOT NULL,       -- 'sari_pas', 'kahverengi_pas', 'septoria', 'yaprak_lekesi', 'basak_yanikligi'
    day          date NOT NULL,
    favourable   boolean NOT NULL,    -- o gün enfeksiyona uygun mu
    level        text NOT NULL CHECK (level IN ('dusuk', 'orta', 'yuksek')),
    PRIMARY KEY (season_id, disease, day)
);

-- Sezon geneli özet: fenoloji, çiçeklenme, verim tahmini.
CREATE TABLE engine.season_summary (
    season_id             bigint PRIMARY KEY REFERENCES app.season (id),
    green_up              date,
    peak                  date,
    senescence            date,
    green_days            real,
    senescence_early_frac real,       -- medyandan 5+ gün erken sararan alan oranı
    flowering_from        date,
    flowering_to          date,
    yield_ratio           real,       -- FAO-33, su açığından
    engine_version        text NOT NULL,
    updated_at            timestamptz NOT NULL DEFAULT now()
);

-- Üretilen görseller ve rasterlar. Dosya nesne deposunda (S3 uyumlu), burada yalnızca anahtar.
-- bounds: haritada üst üste koymak için (web haritasında resim katmanı).
CREATE TABLE engine.asset (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    field_id        bigint NOT NULL REFERENCES app.field (id),
    season_id       bigint REFERENCES app.season (id),
    day             date,             -- tarihli görüntüler için; sezon özetlerinde boş
    kind            text NOT NULL CHECK (kind IN ('scene_panel', 'ndvi_map', 'ndre_map', 'ndmi_map',
                                                  'series_chart', 'phenology_map', 'damage_map',
                                                  'radar_chart', 'disease_chart')),
    format          text NOT NULL CHECK (format IN ('png', 'gif', 'tif')),
    storage_key     text NOT NULL UNIQUE,
    bounds          geometry(Polygon, 4326),
    width           int,
    height          int,
    engine_version  text NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now()
);
-- aynı tarla, tür, biçim ve gün için tek kayıt (yeniden üretimde güncellenir)
CREATE UNIQUE INDEX asset_natural_ux
    ON engine.asset (field_id, kind, format, coalesce(day, '-infinity'::date), coalesce(season_id, 0));

-- ============================================================== roller ve yetkiler
-- Parolalar ve giriş yetkisi kurulumda verilir; burada yalnızca yetki çerçevesi.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agro_app') THEN
        CREATE ROLE agro_app NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agro_engine') THEN
        CREATE ROLE agro_engine NOLOGIN;
    END IF;
END $$;

GRANT USAGE ON SCHEMA app, engine TO agro_app, agro_engine;

-- Spring: app şemasında her şey, engine şemasını yalnızca okur
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA app TO agro_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA app TO agro_app;
GRANT SELECT ON ALL TABLES IN SCHEMA engine TO agro_app;

-- Python: engine şemasında her şey, app şemasını yalnızca okur
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA engine TO agro_engine;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA engine TO agro_engine;
GRANT SELECT ON ALL TABLES IN SCHEMA app TO agro_engine;
