"""Ayarlanabilir eşikler ve sabitler, tek yerde.

Buradaki değerler genel literatür değerleri ya da senin tarlalarındaki kör testlerle
ayarlanmış başlangıç değerleridir. Bir eşiği değiştirmek için yalnızca burayı değiştir;
komut satırındaki seçenekler varsayılanlarını buradan alır.
"""

# ---------------------------------------------------------------- su dengesi ve karar
HORIZON_DAYS = 2          # sulama kararında hava tahmininde kaç gün ileri bakılır
RAIN_COVER_FRAC = 0.5     # beklenen yağış açığın bu kadarını kapatıyorsa sulama ertelenir
EFFECTIVE_RAIN_FRAC = 0.2  # ET0'ın bu oranından az günlük yağış etkisiz sayılır

# Tipik uygulama randımanları (yerel değerlerle değiştirilmeli)
EFFICIENCY = {"damla": 0.90, "yagmurlama": 0.75, "salma": 0.60}
# Sulamanın ıslattığı yüzey oranı fw (FAO-56 Tablo 20). Yağmur her yeri ıslatır (1.0).
# Damlada yalnızca damlatıcı çevresi ıslanır; buharlaşma o küçük alandan olur.
WETTED_FRACTION = {"damla": 0.35, "yagmurlama": 1.0, "salma": 1.0}
RAIN_FW = 1.0
KC_MIN = 0.15             # kuru çıplak toprağın en düşük Kc'si (FAO-56 Denk. 76, Kc_min)

# ---------------------------------------------------------------- NDVI -> Kc
NDVI_SOIL = 0.15          # çıplak toprak NDVI'ı (bitki örtüsü oranı = 0)
NDVI_FULL = 0.80          # tam örtü NDVI'ı (bitki örtüsü oranı = 1)
KC_MAX_GAP_DAYS = 20      # en yakın uydu gözlemi bundan uzaksa tablo Kc kullanılır
CLOUD_DIP = 0.15          # Kc serisinde tekil bulut düşüşü sayılacak NDVI farkı
CLOUD_DIP_WINDOW = 12

# ---------------------------------------------------------------- Sentinel-2
S2_STAC_URL = "https://earth-search.aws.element84.com/v1"
S2_COLLECTION = "sentinel-2-l2a"
S2_CACHE_DIR = ".uydu_onbellek"
# blue + aot (aerosol optik kalınlığı): SCL'nin kaçırdığı pus ve ince bulut için.
# rededge1 = B05 (705 nm, 20 m): klorofile duyarlı kırmızı kenar, NDRE için.
S2_CORE_BANDS = ["blue", "red", "nir", "swir16", "rededge1", "aot", "scl"]
# ESA biyofiziksel modeli için ek bantlar (B03, B06, B07, B8A, B12). Eski önbellekte yoksa
# yalnızca bunlar indirilip günün dosyasına eklenir.
S2_BIOPHYS_BANDS = ["green", "rededge2", "rededge3", "nir08", "swir22"]
S2_BANDS = S2_CORE_BANDS + S2_BIOPHYS_BANDS
S2_RESAMPLING = {"swir16": "bilinear", "swir22": "bilinear", "rededge1": "bilinear", "rededge2": "bilinear",
                 "rededge3": "bilinear", "nir08": "bilinear", "aot": "bilinear", "*": "nearest"}
VALID_SCL = (4, 5)        # 4 = bitki örtüsü, 5 = çıplak toprak; bulut/gölge/kar/su atılır
MAX_CLOUD = 60            # sahne bulut üst sınırı (%); tarla üstü ayrıca piksel bazında ayıklanır
MIN_VALID = 0.6           # bir tarihin sayılması için gereken bulutsuz piksel oranı
FIELD_INSET_M = 10        # tarla sınırından içeri çekme (yol, komşu tarla karışmasın)

# ESA biyofiziksel modeli (optical/biophys.py)
BIOPHYS_LAI_MIN = 1.0       # yaprak başına klorofil/su ancak bu yaprak alanının üstünde hesaplanır
BIOPHYS_MIN_DOMAIN = 0.5    # tarla piksellerinin en az bu kadarı modelin tanım alanındaysa "iyi" güven
BIOPHYS_MIN_RATIO_PIXELS = 0.3  # yaprak başına değer için yeterli yapraklı piksel oranı

# Bitki ve su değerlendirmesi (analysis/assessment.py) — başlangıç değerleri, sahayla kalibre edilecek
ASSESS_PRIOR_OBS = 3          # yaprak değişimi: önceki kaç net gözlemin medyanına göre
ASSESS_LAI_DROP = 0.20        # yaprak alanı bu oranda düştüyse "yaprak kaybı"
ASSESS_CAB_DROP = 0.15        # yaprak klorofili bu oranda düştüyse (yaprak alanı düşmeden) "sararma"
ASSESS_MIN_REFERENCE = 4      # su referansı için gereken stressiz net gözlem sayısı
ASSESS_CW_DROP = 0.15         # yaprak suyu referansın bu oranda altındaysa
ASSESS_NDMI_Z = 1.5           # NDMI, yeşilliğine göre beklenenden bu kadar standart sapma düşükse
ASSESS_NDMI_SIGMA_MIN = 0.02  # NDMI kalıntısının en küçük standart sapması (az gözlemde aşırı duyarlılığı önler)
ASSESS_KS_LOOKBACK_DAYS = 3   # FAO-56 stresine o gün ve önceki kaç güne bakılır
NDYI_FLOWER_RISE = 0.05       # kanola: sarılık indeksi sezon medyanının bu kadar üstündeyse çiçeklenme

# Bulut maskesi (optical/cloudmask.py)
# Sağlayıcılar: "scl" (L2A sahne sınıflaması), "fmask4" (önceden hesaplanmış Fmask 4 bandı),
# "cloudscore" (CloudScore+ cs_cdf bandı). "+" ile birleştirilir ("scl+fmask4"); sonuna ":dN"
# eklenirse maskelenen bölge N piksel genişletilir ("scl:d1"). Komut satırı: --maske
CLOUD_MASK = "scl"
CLOUD_MASK_COMBINE = "all"   # "all": hepsi temiz demeli (tutucu) | "majority": çoğunluk (en az 3)
CLOUD_SCORE_CLEAR = 0.60     # CloudScore+ cs_cdf bunun üstündeyse temiz; başlangıç değeri, kalibre edilecek
FMASK_CLEAR = (0,)           # Fmask 4 sınıfları: 0 kara, 1 su, 2 bulut gölgesi, 3 kar, 4 bulut, 255 veri yok
S2_MASK_BANDS = ["fmask", "cs_cdf"]   # dışarıda üretilip önbelleğe eklenen bantlar (cache.attach_band)

# Zaman serisi aykırı değer filtresi (optical/outliers.py)
# Ölçüm (16 Kasım 2026, Amasya önbelleği, 12 tarla, 335 iç gözlem): SCL + pus filtresinden sonra
# hiçbir gözlemi ayıklamadı (en derin çukur 0,07). Gerçek serilere yapay bulut çukuru eklenince
# tespit oranı: 0,10 → %26, 0,15 → %75, 0,20 → %92, 0,30 → %100; yanlış ayıklama ~%1-2.
# Tanzanya gibi bulutlu bölgede eşikler elle etiketlenmiş görüntülerle yeniden ayarlanmalı.
OUTLIER_FILTER = True        # False: filtre kapalı. Komut satırı: --aykiri-kapali
OUTLIER_MIN_DIP = 0.10       # en küçük çukur derinliği (NDVI); komşular bundan en az yarısı kadar yüksek olmalı
OUTLIER_Z = 3.5              # artıkların robust standart sapmasının kaç katı
OUTLIER_SIGMA_MIN = 0.03     # gürültü tahmininin tabanı (az gözlemde aşırı duyarlılığı önler)
OUTLIER_MAX_GAP_DAYS = 30    # komşu gözlem bundan uzaksa değerlendirilmez

# Pus filtresi
MAX_AOT = 0.30            # tarla medyan AOT bunun üstündeyse tarih puslu
MAX_BLUE_RISE = 0.025     # bitki döneminde mavi, çevredeki günlerden bu kadar yüksekse puslu
MAX_BLUE = 0.18           # mavi bu kadar parlaksa kar ya da kalın pus (çıplak toprak ~0.05–0.12)
HAZE_WINDOW_DAYS = 20
HAZE_VEGETATED_NDVI = 0.3  # mavi artış kuralı yalnızca bu NDVI'ın üstündeki dönemde uygulanır

# Düşüş tespiti
MIN_DROP = 0.10           # ani düşüş sayılacak en küçük NDVI farkı
DROP_MAX_GAP = 20         # iki gözlem arası bundan uzunsa düşüş aranmaz
PATCHY_SPREAD = 0.10      # tarla içi dağılım bu kadar artarsa düşüş "lekeli"

# Fenoloji
PHENO_FRACTION = 0.5      # yeşerme/sararma: taban ile zirve arasındaki bu seviye
PHENO_MIN_OBS = 6
PHENO_MIN_AMPLITUDE = 0.2
PHENO_DIP = 0.08          # tekil bulut kalıntısı sayılacak düşüş

# ---------------------------------------------------------------- Sentinel-1
S1_STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
S1_COLLECTION = "sentinel-1-rtc"
S1_CACHE_DIR = ".radar_onbellek"
WET_THRESHOLD_DB = 1.5    # aynı yörüngenin mevsimsel seviyesinden bu kadar yüksek = ıslanma
ANOMALY_WINDOW_DAYS = 30
RAIN_FOR_WET_MM = 5.0     # ıslanmadan önceki günlerde bu kadar yağış varsa "yağmur"
RAIN_LOOKBACK_DAYS = 3
RADAR_MIN_VALID = 0.8
