-- ESA biyofiziksel modeli (yaprak alanı, klorofil, su), kanola ve bitki/su değerlendirmesi.

ALTER TABLE app.season DROP CONSTRAINT season_crop_check;
ALTER TABLE app.season ADD CONSTRAINT season_crop_check
    CHECK (crop IN ('aycicegi', 'misir', 'sogan', 'bugday', 'arpa', 'kanola'));

-- Tarla medyanları (agro_engine.optical.series.Observation). Ek bantlar indirilmemiş eski
-- günlerde boş.
ALTER TABLE engine.optical_obs
    ADD COLUMN lai                 real,     -- yaprak alanı indeksi, m²/m²
    ADD COLUMN lai_p10             real,
    ADD COLUMN lai_p90             real,
    ADD COLUMN ccc                 real,     -- kanopi klorofili, µg/cm² zemin
    ADD COLUMN cwc                 real,     -- kanopi suyu, g/cm² zemin
    ADD COLUMN fcover              real,
    ADD COLUMN fapar               real,
    ADD COLUMN cab                 real,     -- yaprak klorofili, µg/cm² yaprak (az yaprakta boş)
    ADD COLUMN cw                  real,     -- yaprak suyu, g/cm² yaprak
    ADD COLUMN bio_domain          real,     -- piksellerin modelin tanım alanındaki oranı
    ADD COLUMN bio_low_confidence  boolean,
    ADD COLUMN angles_approx       boolean,
    ADD COLUMN ndyi                real;     -- sarılık indeksi (kanola çiçeklenmesi)

ALTER TABLE engine.asset DROP CONSTRAINT asset_kind_check;
ALTER TABLE engine.asset ADD CONSTRAINT asset_kind_check
    CHECK (kind IN ('scene_panel', 'ndvi_map', 'ndre_map', 'ndmi_map', 'series_chart', 'phenology_map',
                    'damage_map', 'radar_chart', 'disease_chart', 'lai_map', 'cab_map'));

-- Sezonun her net uydu günü için bitki ve su değerlendirmesi (analysis/assessment.py).
CREATE TABLE engine.assessment (
    season_id       bigint NOT NULL REFERENCES app.season (id) ON DELETE CASCADE,
    day             date NOT NULL,
    canopy          text CHECK (canopy IN ('normal', 'sararma', 'yaprak_kaybi')),
    water           text CHECK (water IN ('normal', 'su_stresi', 'kontrol', 'model_kuru')),
    confidence      text CHECK (confidence IN ('yuksek', 'orta', 'dusuk')),
    skipped         text,           -- değerlendirilmediyse sebebi
    details         jsonb NOT NULL DEFAULT '{}',
    engine_version  text NOT NULL,
    computed_at     timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (season_id, day)
);
