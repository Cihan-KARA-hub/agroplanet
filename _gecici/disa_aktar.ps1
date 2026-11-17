# Tarla Takip: analiz için veritabanından CSV dışa aktarma (yalnızca okur, hiçbir şeyi değiştirmez)
$ErrorActionPreference = "Stop"
$out = Join-Path $PSScriptRoot "disa_aktar"
New-Item -ItemType Directory -Force -Path $out | Out-Null
$q = [ordered]@{
  "tarlalar"      = "SELECT id, name, round(area_m2::numeric) AS area_m2, soil_texture, irrigation_method, ST_Y(centroid) AS lat, ST_X(centroid) AS lon, archived_at FROM app.field ORDER BY id"
  "sezonlar"      = "SELECT id, field_id, crop, planting_date, harvest_date, expected_end, normal_yield_kg_da, actual_yield_kg_da FROM app.season ORDER BY id"
  "olaylar"       = "SELECT field_id, day, kind, detail FROM app.field_event ORDER BY field_id, day"
  "sulamalar"     = "SELECT season_id, day, gross_mm, method FROM app.irrigation ORDER BY season_id, day"
  "calisma"       = "SELECT DISTINCT ON (field_id) field_id, status, steps::text AS steps, error, finished_at FROM engine.run_field ORDER BY field_id, started_at DESC"
  "uydu"          = "SELECT * FROM engine.optical_obs ORDER BY field_id, day"
  "degerlendirme" = "SELECT season_id, day, canopy, water, confidence, skipped, details::text AS details FROM engine.assessment ORDER BY season_id, day"
  "su_dengesi"    = "SELECT season_id, day, dap, kc, kcb, ke, kc_source, zr_m, et0_mm, etc_adj_mm, evap_mm, p_eff_mm, irrigation_mm, dp_mm, dr_mm, raw_mm, taw_mm, ks, in_season FROM engine.water_balance_daily ORDER BY season_id, day"
  "ozet"          = "SELECT * FROM engine.season_summary ORDER BY season_id"
  "tespitler"     = "SELECT field_id, season_id, kind, subtype, day_from, day_to, magnitude, patchy, details::text AS details FROM engine.detection ORDER BY field_id, day_to"
  "hava_ozet"     = "SELECT field_id, count(*) AS gun, min(day) AS ilk, max(day) AS son, count(u2_ms) AS ruzgar_olan, count(rh_min) AS nem_olan, round(sum(precip_mm)::numeric) AS toplam_yagis FROM engine.weather_daily GROUP BY field_id ORDER BY field_id"
}
foreach ($name in $q.Keys) {
  $sql = "COPY (" + $q[$name] + ") TO STDOUT WITH CSV HEADER"
  $rows = docker exec agro-db psql -U agro_owner -d agro -v ON_ERROR_STOP=1 -c $sql
  [System.IO.File]::WriteAllLines((Join-Path $out "$name.csv"), [string[]]$rows, (New-Object System.Text.UTF8Encoding $false))
  Write-Host ("{0,-14} {1,6} satır" -f $name, ($rows.Count - 1))
}
Write-Host "Bitti: $out"
