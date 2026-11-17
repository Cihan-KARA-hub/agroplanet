-- FAO-56 çift katsayılı su dengesi (Kc = Ks·Kcb + Ke) ve iklim düzeltmesi için ek sütunlar.
-- Hepsi boş bırakılabilir: eski kayıtlar ve iklim verisi gelmeyen günler bozulmaz.

-- Kcb_mid ve Kc_max'ın iklim düzeltmesi (Denk. 70, 72): 2 m rüzgâr ve günün en düşük nemi.
ALTER TABLE engine.weather_daily
    ADD COLUMN u2_ms  real,
    ADD COLUMN rh_min real;

ALTER TABLE engine.forecast_daily
    ADD COLUMN u2_ms  real,
    ADD COLUMN rh_min real;

-- kc artık Kcb + Ke (toplam). Ayrıca: terleme katsayısı, buharlaşma katsayısı ve miktarı,
-- yüzey katmanının açığı ve kapasitesi, günün ürün sezonu içinde olup olmadığı.
ALTER TABLE engine.water_balance_daily
    ADD COLUMN kcb       real,
    ADD COLUMN ke        real,
    ADD COLUMN evap_mm   real,
    ADD COLUMN de_mm     real,
    ADD COLUMN tew_mm    real,
    ADD COLUMN in_season boolean;
