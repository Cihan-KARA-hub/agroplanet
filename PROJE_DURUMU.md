# Proje durumu: Tarla Takip (agro-engine)

Son güncelleme: 16 Kasım 2026. Yeni bir sohbette "PROJE_DURUMU.md'yi oku, oradan devam edelim" de.

## Ürün

Çiftçiye tarla bazında günlük rapor: yaklaşan hava, tarlanın durumu (uydu, radar), sulama önerisi,
hastalık riski. Geçmiş sezonlar aynı analizlerle görülebilir. Test sahası: Cihan'ın Amasya'daki
tarlaları (buğday, buğday 2, tarla 2, soğan; ayçiçeği tarlasının sınırı henüz yok).

## Modüller (bu klasörde)

```
Python worker (cron) ──► PostgreSQL + PostGIS ◄── agro-web (Spring Boot) ◄── agro-ui (React)
        │                 app şeması: agro-web yazar          │
        │                 engine şeması: worker yazar          │
        └──────► görsel deposu (PNG) ◄─────────────────────────┘
```

| Klasör | Ne | Çalıştırma |
| --- | --- | --- |
| `agro-engine-1` | Python hesaplama motoru: FAO-56 su dengesi, Sentinel-2 (NDVI/NDRE/NDMI, pus filtresi, düşüş, hasar, fenoloji), Sentinel-1 radar, hastalık riski. CLI + worker | `py -m agro_engine ...` |
| `agro-web` | Spring Boot 4 REST API, Flyway şeması, geliştirme veritabanı (docker compose) | `docker compose up -d`, `.\mvnw spring-boot:run` |
| `agro-ui` | React 19 + Vite arayüz | `npm run dev` → http://localhost:5173 |
| `_eski_surum_2026-10-27`, `_gecici` | eski kod kopyası ve aktarım dosyaları | silinebilir |

## Verilen kararlar

- Veritabanında iki şema, iki sahip: `app` (Spring yazar), `engine` (worker yazar); roller
  (`agro_owner`, `agro_app`, `agro_engine`) ile zorunlu. Bütün migration'lar agro-web'de Flyway.
- Worker ve Spring birbirini çağırmaz; tek bağlantı veritabanı ve görsel deposu.
- Her tarlanın tek sahibi (paylaşım sonra). Kimlik doğrulama yok, geçici `X-User-Id` başlığı.
- Tarla silinmez, arşivlenir. Aynı tarlada sezonlar üst üste binemez; hasatsız sezon açık.
- Kodda İngilizce isimler, kullanıcının gördüğü her yerde Türkçe. DTO'lar Java record.
- WhatsApp bildirimi sonraya; şimdilik web sitesi.
- Kural tabanlı hesaplama; LLM yalnızca yorum/iletişim için (sayı üretmez, ilaç önermez). Sonra
  etiketlerden öğrenen sınıflandırıcı.

## Kör testlerden öğrenilenler (2025-26)

- Ayçiçeği: model verim kaybını tuttu (300/400 kg).
- Buğday: su stresi yok dedi, doğru; kayıp dolu/seyrek bitki/sülük kaynaklı.
- Tarla 2 dolusu (3 Haziran) NDVI'da olgunlaşmadan ayrılamadı; kontrol tarlası (buğday 2) şart.
- Buğday 2: hasat ~25–29 Haziran, Eylül başı sürüm ve Mayıs sonu yağmuru (Open-Meteo kaçırdı)
  radarla doğru bulundu. İlk buğdaydan 8 gün erken sarardı, 13 gün kısa yeşil kaldı; tarla
  içinde düzgün (bölgesel değil). Gübre şeritleri NDRE'de net.
- NDVI zirvede doyuyor (0,95); NDRE iki tarlayı 3–4 kat iyi ayırıyor.
- Pus filtresi 12 Mayıs pusunu (AOT 0,35) ve 20 Aralık karını yakaladı.
- Soğan: radar yaz boyu düzenli sulamayı ve sulamanın Ağustos sonu kesildiğini gördü; tek tek
  haftalık sulamaları ayıramadı.

## Durum

| Adım | Durum |
| --- | --- |
| Python motoru, refaktör, Git | ✅ |
| Şema, roller, Flyway V1 | ✅ |
| agro-web: tarla, sezon, sulama, olay CRUD (13 entegrasyon testi) | ✅ |
| agro-ui: tarla listesi, haritada sınır çizme, sezon/sulama/olay | ✅ |
| Worker: sezonları işleyip engine şemasına yazma | ✅ (Cihan'ın makinesinde canlı veriyle çalıştırılacak) |
| agro-web: sezon analizi ucu, görsel ucu | ✅ (Cihan'ın makinesinde canlı veriyle çalıştırılacak) |
| agro-ui: sezon analiz sayfası (geçmiş sezonlar dahil) | ✅ (Cihan'ın makinesinde canlı veriyle çalıştırılacak) |
| **Günlük tahmin + öneri ekranı, bildirim** | sıradaki |
| Kimlik doğrulama, sunucu (Hetzner), MinIO | sonra |
| SoilGrids, toprak haritası, fotoğrafla hastalık teşhisi | sonra |

## Çalışma notları (Claude için)

- Kullanıcının klasörü bağlı: `C:\Users\cihan\OneDrive\Masaüstü\agro-engine`. Dosyalar oraya
  tar + Python ile açılarak yazılıyor; sonrasında md5 ile doğrulanıyor. Aynı aktarım yolunu
  tekrar kullanmak eski dosyayı yazabiliyor: her teslimde yeni yol.
- Bu klasörde silme izni yok; eski dosyalar `_eski_surum_*` altına taşınıyor.
- Claude'un ortamı Maven Central'a, Earth Search'e, Planetary Computer'a ve Open-Meteo'ya erişemiyor.
  Ağ isteyen komutları Cihan Windows'ta (`py`, `.\mvnw`, `npm`) çalıştırıyor. Java bağımlılıkları
  `_gecici\libs` üzerinden aktarıldı.

## FAO-56 su dengesi (2 Kasım 2026)

- Çift katsayılı yöntem: tüketim = (Ks·Kcb + Ke)·ET0. Kcb (terleme) uydu NDVI'ından
  (Allen ve Pereira 2009 yoğunluk katsayısı), Ke (topraktan buharlaşma) 10 cm'lik yüzey
  katmanı dengesinden (FAO-56 Bölüm 7, Denk. 69–79). Kök bölgesi Bölüm 8, Denk. 84–88.
- Kcb_mid/Kcb_end ve Kc_max, sezonun rüzgâr (2 m) ve en düşük nemine göre düzeltilir
  (Denk. 70, 72). Hava: Open-Meteo wind_speed_10m_mean, relative_humidity_2m_min; desteklenmezse
  standart iklim (2 m/s, %45).
- Sezon evreleri hasat/beklenen bitiş tarihine orantılı ölçeklenir.
- DB: Flyway V2 (weather_daily/forecast_daily u2_ms, rh_min; water_balance_daily kcb, ke,
  evap_mm, de_mm, tew_mm, in_season).
- Açık karar: ekimde toprak nemi. Şu an ekim günü toprak tarla kapasitesinde varsayılıyor;
  sonbahar ekiminde gerçekçi değil. Seçenek: hesabı ekimden 2–3 ay önce çıplak toprakla başlatmak.
- Bilinçli basitleştirmeler: yüzey akışı (RO) ve kılcal yükselme 0; kök büyürken yeni katman
  tarla kapasitesinde.

## Bitki ve su değerlendirmesi (4 Kasım 2026)

- Bölge: Amasya–Tokat. Ürünler: buğday, arpa, mısır, ayçiçeği, kanola (eklendi), soğan.
- ESA Sentinel-2 biyofiziksel modeli (SNAP, Weiss ve Baret 2016) numpy ile:
  yaprak alanı (LAI), kanopi klorofili ve suyu; yaprak başına klorofil (Cab) ve su (Cw)
  LAI ≥ 1'de. ESA test vakalarıyla doğrulandı (kanopi suyu ESA'nın test kümesinde yok).
  Katsayılar: agro_engine/optical/biophys_coeffs (kaynak GPL-3.0 depo; lisans notu orada).
- Ek bantlar: green, rededge2, rededge3, nir08, swir22; eski önbellekte yalnızca bunlar
  indirilir. Açılar sahne metadata'sından; yoksa güneş konumu hesabı + yaklaşık bakış.
- Değerlendirme (analysis/assessment.py): yaprak kaybı / sararma; su = uydu (yaprak suyu +
  NDMI kalıntısı, tarlanın önceki stressiz günlerine göre) × FAO-56 Ks. Kanola çiçeklenmesi
  (NDYI), mısır püskülü, ayçiçeği tablası, sararma sonrası, az yaprak dönemlerinde yok.
- DB: Flyway V3 (optical_obs biyofizik sütunları, engine.assessment, kanola, lai/cab haritaları).
- Ertelendi: GDD ve bölge referansı; ürüne özel PROSAIL ağı (aşama 2).
- Kalibrasyon bekleyen: eşikler (config.py ASSESS_*), kanola Kcb/evreler (Tablo 17/11 doğrulanmadı).


## Bulut maskesi ve aykırı değer filtresi (16 Kasım 2026)

Amaç: Tanzanya'daki tek yıllık ürünler (şeker kamışı, mısır vb.) için, bulutlu bölgede maskenin
tek bir algoritmaya bağlı kalmaması ve kaçan bulutun seriyi bozmaması.

- `optical/cloudmask.py`: değiştirilebilir maske arayüzü. Sağlayıcılar: `scl` (varsayılan,
  davranış değişmedi), `fmask4`, `cloudscore`. Birleştirme ve genişletme tek metinle:
  `scl+fmask4` (hepsi temiz demeli), `scl:d1` (1 piksel genişlet), `config.CLOUD_MASK_COMBINE =
  "majority"` ile çoğunluk. Ayar: `config.CLOUD_MASK` ya da komut satırında `--maske`.
- `fmask4` ve `cloudscore` yalnızca iskelet: bantları (`fmask`, `cs_cdf`) önbellekte yoksa açık
  hata verir. Bantlar dışarıda üretilip `optical.cache.attach_band(npz_yolu, "fmask", dizi)` ile günün
  dosyasına eklenir. Henüz yok: Fmask 4'ü L1C sahnesinde çalıştırma, çıktıyı önbellek ızgarasına
  yeniden örnekleme, CloudScore+ indirme. Fmask 4'ün lisansını (GERSL; python-fmask GPL-3.0
  ve Fmask 4'ü uygulamıyor) ticari kullanımdan önce kontrol et.
- `optical/outliers.py`: bulut ve pus filtresinden sonra, iki komşusundan da belirgin düşük olan
  ve komşular arası doğrunun altındaki tek günlük çukurları ayıklar (kalıcı düşüşler, yani dolu,
  hasat, olgunlaşma, korunur). Son gözlem değerlendirilemez. Kapatma: `--aykiri-kapali`.
- Ölçüm: Amasya önbelleğinde (12 tarla) hiçbir gözlemi ayıklamadı; yapay çukurla tespit: 0,15 →
  %75, 0,20 → %92, 0,30 → %100. Tanzanya'da eşikler (config.py OUTLIER_*) etiketli görüntüyle
  ayarlanmalı.
- Sıradaki: Tanzanya sahnelerinden 20-30 görüntüyü elle etiketleyip SCL, Fmask 4 ve CloudScore+'ı
  kaçırılan bulut oranına göre karşılaştırmak (literatür bölgeye özel sıralama vermiyor).
