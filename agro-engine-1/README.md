# agro-engine

Tarla bazında sulama önerisi, Sentinel-2 / Sentinel-1 uydu analizi ve hastalık riski.

## Kurulum

```
py -m pip install -e .[radar]
```

Sulama ve hastalık modülleri yalnızca Python standart kütüphanesiyle çalışır;
uydu ve radar için `[uydu]` / `[radar]` ekleri gerekir.

## Komutlar

Hepsi tek giriş noktasından çalışır: `py -m agro_engine <komut> ...`
(kurulumdan sonra kısaca `agro <komut> ...`). Her komutun seçenekleri için `--help`.

| Komut | Ne yapar |
| --- | --- |
| `sulama` | Geçmiş sezonu su dengesiyle oynatır: gerçek sulamalar ve modelin önerisi yan yana, tahmini verim |
| `hastalik` | Saatlik hava verisinden sarı pas, kahverengi pas, septorya, arpa yaprak lekeleri, başak yanıklığı riski |
| `uydu seri` | Sentinel-2 NDVI / NDRE / NDMI zaman serisi; pus ve kar otomatik ayıklanır, ani düşüşler sınıflanır |
| `uydu hasar` | Olay öncesi / sonrası NDVI karşılaştırması (dolu, sel, don) |
| `uydu goruntu` | Her tarih için NDVI / NDRE / NDMI haritaları, özet sayfaları ve animasyon |
| `uydu fenoloji` | Her 10 m piksel için yeşerme ve sararma tarihi haritası |
| `radar` | Sentinel-1 ıslaklık serisi; ıslanmaları yağmur / sulama adayı olarak ayırır |

### Örnekler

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

`--cevrimdisi`: internete çıkmadan yalnızca önbellekteki görüntülerle çalışır
(`.uydu_onbellek/`, `.radar_onbellek/`). İlk çalıştırmada görüntüler indirilir, sonrakiler önbellekten gelir.

**Tarla sınırı:** [geojson.io](https://geojson.io) üzerinde tarlayı çiz, "Save → GeoJSON" ile kaydet,
`--geojson` ile ver. Sınır verilmezse `--lat --lon` etrafında daire kullanılır.

**Girdi dosyaları:** `sulamalar.csv` (`tarih,mm`: tarlaya verilen brüt su), `kayitlar.csv`
(her tarla ve yıl için ekim, hasat, verim, olaylar; modeli doğrulamak için gereken gerçek).

## Kod yapısı

### Veri akışı

Mor kutular dış kaynaklar, yeşil kutular paketler. Bütün komutlar sonuçlarını `ciktilar/` altına
csv, png, gif ve tif olarak yazar.

```mermaid
flowchart TB
    GJ[tarla.geojson] --> F[field<br/>geometri, maske]
    S2[Sentinel-2<br/>Earth Search] --> O
    S1[Sentinel-1 RTC<br/>Planetary Computer] --> R
    OM[Open-Meteo<br/>hava, tahmin] --> W[weather]
    CSV[sulamalar.csv<br/>kayitlar.csv] --> A

    F --> O[optical<br/>indeksler, pus, seri,<br/>düşüş, hasar, fenoloji]
    F --> R[radar<br/>ıslaklık, yağmur / sulama]
    W -. yağış .-> R
    W --> D[disease<br/>hastalık riski]
    W --> A[analysis<br/>backtest, NDVI→Kc]
    O -- çiçeklenme --> D
    O -- NDVI --> A
    A --> C[core<br/>ET0, su dengesi, karar, verim]

    classDef src fill:#eef,stroke:#88a
    classDef mod fill:#efe,stroke:#7a7
    class GJ,S2,S1,OM,CSV src
    class F,O,R,W,D,A,C mod
```

### Katmanlar

```mermaid
flowchart TB
    CLI["cli/ — komut satırı<br/>sulama · hastalik · uydu · radar"]
    IO["fileio.py — CSV · report/ — grafik ve haritalar"]
    DOM["optical/ · radar/ · disease/ · analysis/<br/>dataclass sonuçlar, NumPy"]
    CORE["core/ — saf hesap · field/ — geometri"]
    EXT["weather/ · optical/stac, cache · radar/stac, cache<br/>dış kaynaklar ve önbellek"]
    CFG["config.py · errors.py · reporting.py"]

    CLI --> IO
    CLI --> DOM
    IO --> DOM
    DOM --> CORE
    DOM --> EXT
    CORE -.-> CFG
    DOM -.-> CFG
```

Oklar "kullanır" anlamında. Alt katmanlar üst katmanları bilmez: `optical` ya da `core`
hiçbir zaman `cli`, `fileio` veya `report` içe aktarmaz. Servis katmanı (FastAPI)
`cli`'nin yerine geçecek ve aynı alt katmanları kullanacak.

### Klasörler

```
agro_engine/
  config.py    bütün eşikler ve sabitler (pus, düşüş, NDVI->Kc, radar...) tek yerde
  core/        FAO-56 ET0, ürün ve toprak parametreleri, su dengesi, sulama kararı, verim
  weather/     Open-Meteo istemcisi
  field/       tarla geometrisi, UTM, 10 m ızgara, tarla maskesi (S2 ve S1 ortak)
  optical/     Sentinel-2: stac, cache, indices, quality (pus), series, events (düşüş),
               damage, phenology, scene (tarla için veri hazırlığı)
  radar/       Sentinel-1: stac, cache, series (ıslanma, yağmur/sulama ayrımı)
  disease/     hastalık kuralları
  analysis/    geriye dönük sezon testi, NDVI'dan Kc
  report/      grafikler ve haritalar (matplotlib yalnızca burada)
  fileio.py    CSV okuma/yazma (sütun adları Türkçe)
  cli/         komut satırı
```

Kurallar:
- `core`, `optical`, `radar`, `disease`, `analysis` dosya, CSV ya da grafik bilmez; NumPy dizileri
  ve dataclass'larla çalışır (`Observation`, `DropEvent`, `RadarObservation`, `DiseaseResult`...).
  Servis katmanı (FastAPI) doğrudan bunları çağıracak.
- Beklenen hatalar `AgroError` olarak yükselir; komut satırı mesajı yazar, servis 4xx döner.
- İlerleme ve bilgi mesajları `Reporter` üzerinden gider (komut satırında ekrana, serviste log'a).
- Kodda İngilizce isimler, kullanıcının gördüğü metinlerde Türkçe.

### Bulut maskesi ve aykırı değer filtresi

Hangi pikselin "temiz" sayılacağı `optical/cloudmask.py` içinde tek yerden seçilir:
`py -m agro_engine uydu seri ... --maske scl+fmask4` (ya da `config.CLOUD_MASK`). Sağlayıcılar
`scl` (varsayılan), `fmask4`, `cloudscore`; `+` ile birleşir, `:dN` maskelenen bölgeyi N piksel
genişletir. `fmask4` ve `cloudscore` bantları önbelleğe `optical.cache.attach_band` ile eklenmeli.
Pus filtresinden sonra `optical/outliers.py`, bir sonraki temiz görüntüde toparlanan tek günlük
NDVI çukurlarını ayıklar (`--aykiri-kapali` ile kapanır). Eşikler `config.py` içinde `OUTLIER_*`.

## Veritabanı

Python worker (cron) sonuçları PostgreSQL + PostGIS'e yazar; [agro-web](../agro-web) (Spring Boot)
okur ve web sitesine sunar. Şemanın sahibi agro-web: bootstrap betiği, Flyway migration'ları ve
geliştirme veritabanı (`docker compose`) orada.

- `app` şeması: agro-web yazar, worker okur (kullanıcı, tarla, sezon, sulama, saha olayları).
- `engine` şeması: worker yazar, agro-web okur (hava, tahmin, uydu ve radar gözlemleri, olaylar,
  su dengesi, öneriler, hastalık riski, görseller, çalışma durumu).
- Worker `agro_engine` rolüyle bağlanır; sahiplik rollerle zorunlu.
- `engine` tablolarındaki değişiklikler burada tasarlanır, agro-web'e yeni bir Flyway
  migration'ı (`V<n>__...sql`) olarak eklenir.

## Testler

```
py -m unittest discover -s tests
```

Uydu ve radar testleri sahte GeoTIFF ve STAC kayıtlarıyla çalışır, ağ gerektirmez.

## Bilinen basitleştirmeler

- Yüzey akışı ve kılcal yükselme sıfır; ET₀'ın %20'sinden az yağış etkisiz.
- Kışlık tahıllarda donmuş toprak, kar örtüsü ve kış durgunluğu ayrıca modellenmiyor.
- Verim tahmini sezon toplamı tek katsayıyla yapılıyor (FAO-33); dönem ağırlığı yok.
- Hastalık kuralları literatür eşiklerinin basitleştirilmiş hâli; yerel gözlemle kalibre edilmeli.
- Düşüş sınıflandırması tarla ortalamasına bakıyor; bütün tarlada aynı anda olan hızlı sararmayı
  "hasar olabilir" diye işaretleyebiliyor (fenoloji haritasıyla birleştirilecek).
- Open-Meteo'nun ticari kullanım koşulları ürün satılmadan önce teyit edilmeli.
