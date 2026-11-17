# agro-engine

Per-field irrigation recommendation, Sentinel-2 / Sentinel-1 satellite analysis and disease risk.

## Installation

```
py -m pip install -e .[radar]
```

The irrigation and disease modules run with the Python standard library only;
satellite and radar need the `[uydu]` / `[radar]` extras.

## Commands

All of them run from a single entry point: `py -m agro_engine <command> ...`
(after installation, simply `agro <command> ...`). Use `--help` for each command's options.

| Command | What it does |
| --- | --- |
| `sulama` | Replays a past season with the water balance: actual irrigations and the model's recommendation side by side, estimated yield |
| `hastalik` | Risk of yellow rust, brown rust, septoria, barley leaf blotches and fusarium head blight from hourly weather data |
| `uydu seri` | Sentinel-2 NDVI / NDRE / NDMI time series; haze and snow are removed automatically, sudden drops are classified |
| `uydu hasar` | Before / after NDVI comparison of an event (hail, flood, frost) |
| `uydu goruntu` | NDVI / NDRE / NDMI maps for every date, summary pages and an animation |
| `uydu fenoloji` | Green-up and yellowing date map for every 10 m pixel |
| `radar` | Sentinel-1 wetness series; separates wetting events into rain / irrigation candidates |

### Examples

```
py -m agro_engine sulama --lat 40.761196 --lon 35.478364 --crop aycicegi --planting 2026-04-04 --end 2026-08-15 --soil kumlu_tin --method salma --irrigations sulamalar.csv --normal-yield 400

py -m agro_engine uydu seri --geojson bugday2.geojson --start 2025-10-15 --end 2026-07-31 --out ciktilar/uydu_seri/bugday2_seri
py -m agro_engine uydu goruntu --geojson bugday2.geojson --start 2025-10-15 --end 2026-07-31 --out ciktilar/uydu_goruntuler/bugday2 --goreli --cevrimdisi
py -m agro_engine uydu fenoloji --geojson bugday2.geojson --start 2025-10-15 --end 2026-07-31 --out ciktilar/fenoloji/bugday2 --cevrimdisi
py -m agro_engine uydu hasar --geojson tarla2.geojson --once 2026-05-27 --sonra 2026-06-06 --out ciktilar/hasar/tarla2

py -m agro_engine sulama --lat 40.75396 --lon 35.49495 --crop bugday --planting 2025-10-25 --end 2026-06-27 --soil tin --method salma --normal-yield 1000 --ndvi-csv ciktilar/uydu_seri/bugday2_seri.csv --out ciktilar/su_dengesi/bugday2_backtest.csv
py -m agro_engine hastalik --lat 40.7554 --lon 35.4852 --crop bugday --start 2026-03-01 --end 2026-07-05 --ndvi-csv ciktilar/uydu_seri/bugday_seri.csv --out ciktilar/hastalik/bugday
py -m agro_engine radar --geojson sogan.geojson --start 2026-03-01 --end 2026-10-15 --out ciktilar/radar/sogan_radar
```

`--cevrimdisi` (offline): works only with the images in the cache, without going online
(`.uydu_onbellek/`, `.radar_onbellek/`). Images are downloaded on the first run; later runs use the cache.

**Field boundary:** draw the field on [geojson.io](https://geojson.io), save it with "Save → GeoJSON" and
pass it with `--geojson`. If no boundary is given, a circle around `--lat --lon` is used.

**Input files:** `sulamalar.csv` (`tarih,mm`: gross water applied to the field), `kayitlar.csv`
(sowing, harvest, yield and events for each field and year; the ground truth needed to validate the model).

## Code structure

### Data flow

Purple boxes are external sources, green boxes are packages. All commands write their results under `ciktilar/`
as csv, png, gif and tif.

```mermaid
flowchart TB
    GJ[field.geojson] --> F[field<br/>geometry, mask]
    S2[Sentinel-2<br/>Earth Search] --> O
    S1[Sentinel-1 RTC<br/>Planetary Computer] --> R
    OM[Open-Meteo<br/>weather, forecast] --> W[weather]
    CSV[sulamalar.csv<br/>kayitlar.csv] --> A

    F --> O[optical<br/>indices, haze, series,<br/>drops, damage, phenology]
    F --> R[radar<br/>wetness, rain / irrigation]
    W -. rainfall .-> R
    W --> D[disease<br/>disease risk]
    W --> A[analysis<br/>backtest, NDVI→Kc]
    O -- flowering --> D
    O -- NDVI --> A
    A --> C[core<br/>ET0, water balance, decision, yield]

    classDef src fill:#eef,stroke:#88a
    classDef mod fill:#efe,stroke:#7a7
    class GJ,S2,S1,OM,CSV src
    class F,O,R,W,D,A,C mod
```

### Layers

```mermaid
flowchart TB
    CLI["cli/ — command line<br/>sulama · hastalik · uydu · radar"]
    IO["fileio.py — CSV · report/ — charts and maps"]
    DOM["optical/ · radar/ · disease/ · analysis/<br/>dataclass results, NumPy"]
    CORE["core/ — pure computation · field/ — geometry"]
    EXT["weather/ · optical/stac, cache · radar/stac, cache<br/>external sources and cache"]
    CFG["config.py · errors.py · reporting.py"]

    CLI --> IO
    CLI --> DOM
    IO --> DOM
    DOM --> CORE
    DOM --> EXT
    CORE -.-> CFG
    DOM -.-> CFG
```

Arrows mean "uses". Lower layers know nothing about upper layers: `optical` or `core`
never import `cli`, `fileio` or `report`. The service layer (FastAPI) will replace
`cli` and use the same lower layers.

### Folders

```
agro_engine/
  config.py    all thresholds and constants (haze, drop, NDVI->Kc, radar...) in one place
  core/        FAO-56 ET0, crop and soil parameters, water balance, irrigation decision, yield
  weather/     Open-Meteo client
  field/       field geometry, UTM, 10 m grid, field mask (shared by S2 and S1)
  optical/     Sentinel-2: stac, cache, indices, quality (haze), series, events (drops),
               damage, phenology, scene (data preparation for a field)
  radar/       Sentinel-1: stac, cache, series (wetting, rain/irrigation separation)
  disease/     disease rules
  analysis/    retrospective season test, Kc from NDVI
  report/      charts and maps (matplotlib only here)
  fileio.py    CSV reading/writing (column names are Turkish)
  cli/         command line
```

Rules:
- `core`, `optical`, `radar`, `disease`, `analysis` know nothing about files, CSV or charts; they work with
  NumPy arrays and dataclasses (`Observation`, `DropEvent`, `RadarObservation`, `DiseaseResult`...).
  The service layer (FastAPI) will call them directly.
- Expected errors are raised as `AgroError`; the command line prints the message, the service returns 4xx.
- Progress and info messages go through `Reporter` (to the screen on the command line, to the log in the service).
- English names in code; Turkish in text the user sees.

### Cloud mask and outlier filter

Which pixels count as "clear" is chosen in a single place, `optical/cloudmask.py`:
`py -m agro_engine uydu seri ... --maske scl+fmask4` (or `config.CLOUD_MASK`). The providers are
`scl` (default), `fmask4`, `cloudscore`; they are combined with `+`, and `:dN` dilates the masked area by N pixels.
The `fmask4` and `cloudscore` bands must be added to the cache with `optical.cache.attach_band`.
After the haze filter, `optical/outliers.py` removes single-day NDVI dips that recover on the next
clear image (disabled with `--aykiri-kapali`). The thresholds are `OUTLIER_*` in `config.py`.

## Database

The Python worker (cron) writes results to PostgreSQL + PostGIS; [agro-web](../agro-web) (Spring Boot)
reads them and serves them to the web site. agro-web owns the schema: the bootstrap script, Flyway migrations and
the development database (`docker compose`) are there.

- `app` schema: written by agro-web, read by the worker (user, field, season, irrigation, field events).
- `engine` schema: written by the worker, read by agro-web (weather, forecast, satellite and radar observations, events,
  water balance, recommendations, disease risk, images, job status).
- The worker connects with the `agro_engine` role; ownership is enforced by roles.
- Changes to the `engine` tables are designed here and added to agro-web as a new Flyway
  migration (`V<n>__...sql`).

## Tests

```
py -m unittest discover -s tests
```

The satellite and radar tests run with fake GeoTIFFs and STAC records and need no network.

## Known simplifications

- Surface runoff and capillary rise are zero; rainfall below 20% of ET₀ is treated as ineffective.
- Frozen soil, snow cover and winter dormancy are not modelled separately for winter cereals.
- Yield is estimated from the season total with a single coefficient (FAO-33); there is no stage weighting.
- The disease rules are simplified versions of literature thresholds; they must be calibrated with local observations.
- The drop classification looks at the field mean; it can flag fast yellowing that happens across the whole field at once
  as "possible damage" (to be combined with the phenology map).
- Open-Meteo's commercial-use terms must be confirmed before the product is sold.
