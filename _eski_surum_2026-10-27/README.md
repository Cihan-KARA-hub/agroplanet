# agro-engine

Tarla bazında günlük sulama önerisi üreten hesaplama motoru (Faz 0).
Bağımlılık yok — yalnızca Python 3.10+ standart kütüphanesi.

## Desteklenen ürünler

| `--crop` | Ürün | Varsayılan dönemler (gün) | Not |
| --- | --- | --- | --- |
| `aycicegi` | Ayçiçeği | 25 / 35 / 45 / 25 | Çiçeklenme ve tane dolumu en hassas dönem |
| `misir` | Dane mısır | 30 / 40 / 50 / 30 | Püskül dönemi kritik |
| `sogan` | Kuru soğan (tohumdan) | 15 / 25 / 70 / 40 | Sığ kök, sık ve az sulama |
| `bugday` | Kışlık buğday | 30 / 140 / 40 / 30 | Sonbahar ekimi; kış dahil |
| `arpa` | Kışlık arpa | 30 / 130 / 35 / 25 | FAO'da ayrı satır yok, yaklaşık değer |

Değerler FAO-56'nın genel tablolarından geliyor. Kendi çeşidin ve ekim tarihin için
dönemleri `--stages baslangic,gelisme,orta,son` ile değiştir, ör. `--stages 20,35,50,25`.

## Ne yapıyor

| Modül | İçerik |
| --- | --- |
| `et0.py` | FAO-56 Penman-Monteith günlük ET₀ (FAO-56 Örnek 18 ile test edildi: 3.9 mm/gün) |
| `crops.py` | Ürün parametreleri, Kc eğrisi, kök büyümesi, sulama kesme günü, verim katsayısı (Ky) |
| `soils.py` | Toprak dokusuna göre tarla kapasitesi / solma noktası (FAO-56 Tablo 19 orta değerleri) |
| `water_balance.py` | Kök bölgesi günlük su dengesi (Dr, TAW, RAW, Ks) |
| `decision.py` | Sulama kararı: stres eşiği, hava tahmininde yağış varsa erteleme, olgunlaşmada kesme |
| `recommend.py` | Canlı öneri: "sula / bekle, ne zaman, ne kadar"; nöbet sistemi için `amount_on` |
| `openmeteo.py` | Open-Meteo arşiv + tahmin istemcisi |
| `backtest.py` | Geçmiş sezonu gerçek sulamalarla ve modelin kendi takvimiyle yan yana oynatır |
| `ndvi_kc.py` | Uydu NDVI serisinden günlük Kc; bulut kaynaklı tekil düşüşleri ayıklar |
| `satellite/tarla_uydu.py` | Sentinel-2'den NDVI/NDMI serisi ve olay öncesi/sonrası hasar haritası |

Canlı öneri ve geriye dönük test aynı karar kuralını (`decision.py`) kullanır:

1. Ürün sezonu dışında ya da olgunlaşmaya girmişse sulama yok.
2. Kökteki su stres eşiğinin üstündeyse sulama yok.
3. Önümüzdeki 2 günde beklenen yağış açığın en az yarısını kapatıyorsa sulama ertelenir.
4. Aksi halde kök bölgesini dolduracak kadar sulanır.

## Testler

```
python -m unittest -v
```

## Bir sezonu oynatmak

`sulamalar.csv` (tarlaya verilen brüt su):

```
tarih,mm
2026-07-01,150
2026-07-30,150
```

Ayçiçeği:

```
py -m agro_engine.backtest --lat 40.761196 --lon 35.478364 --crop aycicegi --planting 2026-04-04 --end 2026-08-15 --soil kumlu_tin --method salma --irrigations sulamalar.csv --normal-yield 400
```

Kışlık buğday (ekim sonbaharda):

```
py -m agro_engine.backtest --lat 40.761196 --lon 35.478364 --crop bugday --planting 2025-10-25 --end 2026-07-05 --soil tin --method yagmurlama --normal-yield 450
```

Seçenekler:

- `--soil`: `kum, tinli_kum, kumlu_tin, tin, siltli_tin, silt, siltli_killi_tin, siltli_kil, kil`
- `--method`: `damla, yagmurlama, salma`
- `--forecast mukemmel` (varsayılan): model, kararı verirken sonraki 2 günün gerçekleşen
  yağışını tahmin olarak görür. Gerçek tahminler bazen yanılır, bu yüzden iyimser bir üst sınırdır.
  `--forecast yok`: tahminsiz karar, kıyas için.
- `--normal-yield`: normal yıl verimin (kg/da). Verilirse su açığından tahmini verim hesaplanır
  (FAO-33 formülü, yaklaşık).

Çıktı: iki özet (gerçek sulamalarla / modelin önerisiyle) ve günlük `backtest.csv`.
Model takviminde ertelenen sulamalar ve sulamanın kesildiği gün ayrıca yazılır.

## Uydu katmanı (Faz 2)

`satellite/tarla_uydu.py` Sentinel-2 görüntülerini (10 m, ~5 günde bir, ücretsiz) okur.
Ek kütüphane gerekir:

```
pip install pystac-client odc-stac rasterio pyproj shapely pandas matplotlib
```

**Tarla sınırı:** [geojson.io](https://geojson.io) üzerinde tarlayı çiz, "Save → GeoJSON" ile
`bugday.geojson` olarak bu klasöre kaydet. Sınır vermezsen `--lat --lon` etrafında 30 m'lik
daire kullanılır, ama küçük ve kenarı yola yakın tarlalarda sınır çizmek çok daha doğru sonuç verir.

**1. Sezon serisi** (NDVI = yeşillik, NDMI = bitkideki su):

```
py satellite/tarla_uydu.py seri --geojson bugday.geojson --start 2025-10-15 --end 2026-07-15 --olay 2026-05-20
```

Çıktı: `tarla_seri.csv` ve `tarla_seri.png`. Seride NDRE (kırmızı kenar, klorofil/azot) de
var: gür bitkide NDVI 0.9 civarında doyar, NDRE doymaz; tarla içindeki gübre farkını daha iyi gösterir.
`goruntu` komutu her tarih için NDVI, NDRE ve NDMI haritasını yan yana çizer ve ayrıca `ozet_ndre.png` yazar. Grafikteki gölgeli bant tarla içindeki farkı gösterir:
bant genişse tarlanın bir kısmı diğerinden geride kalmış demektir.

`seri` komutu NDVI'daki ani düşüşleri kendisi bulur, ekrana yazar ve grafikte turuncu
okla numaralandırır. Her düşüş olası sebebine göre sınıflanır: ani (dolu, sel, don, hastalık),
olgunlaşma, hasat ya da geçici bulut kalıntısı. Tarla içinde lekeli bir düşüş ayrıca belirtilir.

**2. Hasar haritası** (dolu, sel, don):

```
py satellite/tarla_uydu.py hasar --geojson bugday.geojson --start 2026-03-01 --end 2026-07-15
```

Tarih vermene gerek yok: model dönem içindeki en şüpheli düşüşü bulur, öncesi ve sonrasındaki
bulutsuz görüntüleri karşılaştırıp `hasar_harita.png` haritasını çıkarır. Olay tarihini biliyorsan
`--olay 2026-05-20` ile doğrudan da verebilirsin.

**3. Uyduyu su dengesine bağlamak:**

```
py -m agro_engine.backtest --lat ... --lon ... --crop aycicegi --planting 2026-04-04 --end 2026-08-15 --soil kumlu_tin --method salma --irrigations sulamalar.csv --normal-yield 400 --ndvi-csv tarla_seri.csv
```

Kc artık tablodan değil, tarlanın gerçek yeşilliğinden hesaplanır (`agro_engine/ndvi_kc.py`).
Seyrek ekilmiş ya da hasar görmüş bir tarlada su ihtiyacı buna göre düşer.
Çıktının sonunda tablo Kc ile uydu Kc arasındaki fark yazılır.

## Hastalık riski (buğday, arpa)

```
py -m agro_engine.hastalik --lat 40.7554 --lon 35.4852 --crop bugday --start 2026-03-01 --end 2026-07-05 --ndvi-csv bugday_seri.csv
```

Saatlik sıcaklık, nem ve yağıştan sarı pas, kahverengi pas, septorya (buğday), arpa yaprak
lekeleri ve başak yanıklığı (Fusarium) için enfeksiyona uygun günleri sayar; son 14 günde
4 ve üzeri uygun gün = yüksek risk. `--ndvi-csv` verilirse çiçeklenme dönemi uydu
zirvesinden bulunur ve başak yanıklığı yalnızca o dönemde aranır. Kurallar yaklaşıktır;
tarlada görülen hastalık ve ilaçlama kayıtlarıyla kalibre edilmelidir.

## Kayıt şablonu

`kayitlar.csv`: her tarla ve yıl için bir satır (ekim, hasat, verim, sulama, dolu/don/hastalık,
ilaçlama). Modeli doğrulamak için gereken "gerçek" bu tablodan gelir; ne kadar çok satır,
o kadar güvenilir model.

## Bilinen basitleştirmeler

- Yüzey akışı ve kılcal yükselme sıfır; ET₀'ın %20'sinden az yağış etkisiz.
- Kışlık tahıllarda donmuş toprak, kar örtüsü ve kış durgunluğu ayrıca modellenmiyor.
- Verim tahmini sezon toplamı tek katsayıyla yapılıyor; hangi dönemde susuz kalındığı
  ayrıca ağırlıklandırılmıyor.
- Open-Meteo'nun ticari kullanım koşulları ürün satılmadan önce teyit edilmeli.

## Sonraki adımlar

- Tahmin belirsizliği: geriye dönük testte gerçek tahmin arşiviyle (ya da gürültülü yağışla) deneme
- Spring Boot + PostGIS backend ile REST entegrasyonu (Faz 1)
- NDVI→Kc sabitlerini (`NDVI_SOIL`, `NDVI_FULL`) gerçek tarla verisiyle kalibre etmek
