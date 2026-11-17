# Project status: Tarla Takip (agro-engine)

Last updated: 16 November 2026. In a new chat, say "read PROJE_DURUMU.md and let's continue from there".

## Product

A daily per-field report for farmers: upcoming weather, field condition (satellite, radar), irrigation
recommendation, disease risk. Past seasons can be viewed with the same analyses. Test site: Cihan's
fields in Amasya (wheat, wheat 2, field 2, onion; the sunflower field's boundary is not drawn yet).

## Modules (in this folder)

```
Python worker (cron) ──► PostgreSQL + PostGIS ◄── agro-web (Spring Boot) ◄── agro-ui (React)
        │                 app schema: written by agro-web     │
        │                 engine schema: written by worker    │
        └──────► image store (PNG) ◄──────────────────────────┘
```

| Folder | What | How to run |
| --- | --- | --- |
| `agro-engine-1` | Python computation engine: FAO-56 water balance, Sentinel-2 (NDVI/NDRE/NDMI, haze filter, decline, damage, phenology), Sentinel-1 radar, disease risk. CLI + worker | `py -m agro_engine ...` |
| `agro-web` | Spring Boot 4 REST API, Flyway schema, development database (docker compose) | `docker compose up -d`, `.\mvnw spring-boot:run` |
| `agro-ui` | React 19 + Vite UI | `npm run dev` → http://localhost:5173 |
| `_eski_surum_2026-10-27`, `_gecici` | old code copy and transfer files | can be deleted |

## Decisions made

- Two schemas in the database, two owners: `app` (written by Spring), `engine` (written by the worker);
  enforced by roles (`agro_owner`, `agro_app`, `agro_engine`). All migrations live in agro-web with Flyway.
- The worker and Spring never call each other; the only link is the database and the image store.
- Each field has a single owner (sharing later). No authentication; temporary `X-User-Id` header.
- Fields are never deleted, only archived. Seasons on the same field cannot overlap; a season without a harvest stays open.
- English names in code; Turkish everywhere the user sees text (for now). DTOs are Java records.
- WhatsApp notifications later; web site for now.
- Rule-based computation; the LLM is only for commentary/communication (it does not produce numbers or
  recommend pesticides). Later, a classifier that learns from labels.

## Lessons from blind tests (2025-26)

- Sunflower: the model captured the yield loss (300/400 kg).
- Wheat: it said there was no water stress, which was correct; the loss came from hail, sparse plants and sunn pest.
- The field 2 hail event (3 June) could not be separated from ripening in NDVI; a control field (wheat 2) is essential.
- Wheat 2: harvest ~25–29 June; the early-September tillage and the late-May rain (missed by Open-Meteo)
  were correctly found with radar. It yellowed 8 days earlier than the first wheat field and stayed green
  13 days shorter; uniform within the field (not regional). Fertiliser strips are clear in NDRE.
- NDVI saturates at the peak (0.95); NDRE separates the two fields 3–4 times better.
- The haze filter caught the 12 May haze (AOT 0.35) and the 20 December snow.
- Onion: radar saw regular irrigation throughout the summer and that irrigation stopped in late August;
  it could not separate individual weekly irrigations.

## Status

| Step | Status |
| --- | --- |
| Python engine, refactor, Git | ✅ |
| Schema, roles, Flyway V1 | ✅ |
| agro-web: field, season, irrigation, event CRUD (13 integration tests) | ✅ |
| agro-ui: field list, boundary drawing on the map, season/irrigation/event | ✅ |
| Worker: process seasons and write to the engine schema | ✅ (to be run with live data on Cihan's machine) |
| agro-web: season analysis endpoint, image endpoint | ✅ (to be run with live data on Cihan's machine) |
| agro-ui: season analysis page (including past seasons) | ✅ (to be run with live data on Cihan's machine) |
| **Daily forecast + recommendation screen, notifications** | next |
| Authentication, server (Hetzner), MinIO | later |
| SoilGrids, soil map, disease diagnosis from photos | later |

## Working notes (for Claude)

- The user's folder is connected: `C:\Users\cihan\OneDrive\Masaüstü\agro-engine`. Files are written there
  by unpacking a tar with Python, then verified with md5. Reusing the same transfer path can write the
  old file again: use a new path for every delivery.
- There is no delete permission in this folder; old files are moved under `_eski_surum_*`.
- Claude's environment cannot reach Maven Central, Earth Search, Planetary Computer or Open-Meteo.
  Cihan runs commands that need the network on Windows (`py`, `.\mvnw`, `npm`). Java dependencies were
  transferred through `_gecici\libs`.

## FAO-56 water balance (2 November 2026)

- Dual crop coefficient method: consumption = (Ks·Kcb + Ke)·ET0. Kcb (transpiration) comes from satellite
  NDVI (Allen and Pereira 2009 density coefficient), Ke (evaporation from soil) from the balance of the
  10 cm surface layer (FAO-56 Chapter 7, Eq. 69–79). Root zone: Chapter 8, Eq. 84–88.
- Kcb_mid/Kcb_end and Kc_max are adjusted for the season's wind (2 m) and minimum humidity (Eq. 70, 72).
  Weather: Open-Meteo wind_speed_10m_mean, relative_humidity_2m_min; if unsupported, standard climate
  (2 m/s, 45%).
- Season stages are scaled in proportion to the harvest/expected end date.
- DB: Flyway V2 (weather_daily/forecast_daily u2_ms, rh_min; water_balance_daily kcb, ke,
  evap_mm, de_mm, tew_mm, in_season).
- Open decision: soil moisture at sowing. Currently the soil is assumed to be at field capacity on the
  sowing day; this is unrealistic for autumn sowing. Option: start the calculation 2–3 months before sowing with bare soil.
- Deliberate simplifications: surface runoff (RO) and capillary rise are 0; as the roots grow, the new
  layer starts at field capacity.

## Crop and water assessment (4 November 2026)

- Region: Amasya–Tokat. Crops: wheat, barley, maize, sunflower, canola (added), onion.
- The ESA Sentinel-2 biophysical model (SNAP, Weiss and Baret 2016) in numpy:
  leaf area index (LAI), canopy chlorophyll and water; chlorophyll per leaf (Cab) and water (Cw)
  where LAI ≥ 1. Validated with the ESA test cases (canopy water is not in ESA's test set).
  Coefficients: agro_engine/optical/biophys_coeffs (source is a GPL-3.0 repository; licence note there).
- Extra bands: green, rededge2, rededge3, nir08, swir22; with an old cache only these are downloaded.
  Angles come from the scene metadata; if missing, a solar position calculation + approximate viewing angle is used.
- Assessment (analysis/assessment.py): leaf loss / yellowing; water = satellite (leaf water + NDMI
  residual, relative to the field's own earlier unstressed days) × FAO-56 Ks. Not available for canola
  flowering (NDYI), maize tassel, sunflower head, post-yellowing, and low-leaf periods.
- DB: Flyway V3 (optical_obs biophysical columns, engine.assessment, canola, lai/cab maps).
- Postponed: GDD and regional reference; crop-specific PROSAIL network (stage 2).
- Awaiting calibration: thresholds (config.py ASSESS_*), canola Kcb/stages (Tables 17/11 not verified).


## Cloud mask and outlier filter (16 November 2026)

Goal: for annual crops in Tanzania (sugarcane, maize, etc.), so that in a cloudy region the mask does not
depend on a single algorithm and a missed cloud does not corrupt the series.

- `optical/cloudmask.py`: a swappable mask interface. Providers: `scl` (default, behaviour unchanged),
  `fmask4`, `cloudscore`. Combining and dilating in a single string: `scl+fmask4` (all must say clear),
  `scl:d1` (dilate by 1 pixel), majority voting with `config.CLOUD_MASK_COMBINE = "majority"`. Setting:
  `config.CLOUD_MASK` or `--maske` on the command line.
- `fmask4` and `cloudscore` are only skeletons: if their bands (`fmask`, `cs_cdf`) are not in the cache they
  raise an explicit error. The bands are produced externally and attached to the day's file with
  `optical.cache.attach_band(npz_path, "fmask", array)`. Not yet done: running Fmask 4 on the L1C scene,
  resampling the output onto the cache grid, downloading CloudScore+. Check the Fmask 4 licence (GERSL;
  python-fmask is GPL-3.0 and does not implement Fmask 4) before commercial use.
- `optical/outliers.py`: after the cloud and haze filter, removes single-day dips that are clearly lower
  than both neighbours and below the line between the neighbours (permanent drops, i.e. hail, harvest,
  ripening, are kept). The last observation cannot be assessed. To disable: `--aykiri-kapali`.
- Measurement: it removed no observation in the Amasya cache (12 fields); detection with an artificial dip:
  0.15 → 75%, 0.20 → 92%, 0.30 → 100%. In Tanzania the thresholds (config.py OUTLIER_*) must be
  tuned with labelled images.
- Next: hand-label 20-30 images from Tanzania scenes and compare SCL, Fmask 4 and CloudScore+ by missed
  cloud rate (the literature gives no region-specific ranking).
