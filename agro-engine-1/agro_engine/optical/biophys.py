"""ESA Sentinel-2 biyofiziksel işlemcisi (SNAP S2 Toolbox, Weiss ve Baret 2016), numpy ile.

Sentinel-2'nin 8 bandından (B03, B04, B05, B06, B07, B8A, B11, B12) ve güneş/bakış
açılarından bitki örtüsünün fiziksel büyüklüklerini çıkarır:

    LAI      yaprak alanı indeksi, m² yaprak / m² toprak
    LAI_Cab  kanopi klorofili (CCC), µg/cm² zemin           = LAI × yaprak klorofili (Cab)
    LAI_Cw   kanopi suyu (CWC), g/cm² zemin                   = LAI × yaprak suyu (Cw)
    FCOVER   yeşil örtü oranı, 0–1
    FAPAR    fotosentezde kullanılan ışık oranı, 0–1

Model, fiziksel bir ışınım modeliyle (PROSAIL) üretilmiş geniş bir bitki örtüsü kümesi
üzerinde eğitilmiş tek gizli katmanlı (5 nöron, tanh) bir sinir ağıdır; ürüne özel
değildir. Katsayılar ESA'nın yayımladığı dosyalardır (bkz. biophys_coeffs/KAYNAK.md),
algoritma SNAP'in Java kodundaki adımların aynısıdır:

  1. girdi normalizasyonu  x' = 2 (x - min) / (max - min) - 1
  2. gizli katman          h = tanh(W1 · x' + b1)
  3. çıkış                 y' = W2 · h + b2,  y = 0.5 (y' + 1) (ymax - ymin) + ymin
  4. tanım alanı: her bant tanım aralığında ve 8 bantlık yansıma "tanım ızgarası"nda mı
     (eğitim kümesinin dış bükey zarfının yaklaşığı). SNAP gibi bayrak olarak tutulur.
  5. uç değerler: tolerans içinde sınıra çekilir, dışındaysa NaN.

Doğrulama (tests/test_biophys.py): ESA'nın test vakalarıyla LAI, FCOVER, FAPAR 3·10⁻⁴,
kanopi klorofili 0.1 µg/cm² içinde aynı. ESA'nın test kümesinde kanopi suyu YOK (depodaki
LAI_Cw_TestCases dosyası FAPAR'ınkinin kopyası); kanopi suyu aynı kod yolundan geçer ama
ESA tarafından da doğrulanmamıştır; tek başına karar verdirilmemelidir.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

COEFF_DIR = os.path.join(os.path.dirname(__file__), "biophys_coeffs")
VARIABLES = ("LAI", "LAI_Cab", "LAI_Cw", "FCOVER", "FAPAR")
#: Ağın girdi sırası: 8 bant (Earth Search varlık adlarıyla) + 3 açı kosinüsü.
INPUT_BANDS = ("green", "red", "rededge1", "rededge2", "rededge3", "nir08", "swir16", "swir22")


def coeff_set(platform: str | None) -> str:
    """ESA yalnızca S2A ve S2B için katsayı yayımlamıştır. S2C, S2A'nın; S2D, S2B'nin
    yörünge ikizidir ve spektral tepkileri yakındır: yaklaşık olarak onlarınki kullanılır."""
    p = (platform or "").lower()
    return "S2B" if p.endswith(("2b", "2d")) else "S2A"


def _csv(path: str) -> np.ndarray:
    return np.loadtxt(path, delimiter=",", ndmin=2)


@dataclass(frozen=True)
class Net:
    norm: np.ndarray        # (11, 2) girdi min, max
    denorm: tuple[float, float]
    w1: np.ndarray          # (5, 11)
    b1: np.ndarray          # (5,)
    w2: np.ndarray          # (5,)
    b2: float
    tolerance: float
    out_min: float
    out_max: float
    domain: np.ndarray      # (2, 8) bant min, max
    grid: frozenset         # tanım ızgarasının hücreleri (SNAP'teki dize anahtarı)

    def raw(self, x: np.ndarray) -> np.ndarray:
        """x: (n, 11) → ağın ham çıktısı (geçerlilik denetimi yok)."""
        lo, hi = self.norm[:, 0], self.norm[:, 1]
        xn = 2 * (x - lo) / (hi - lo) - 1
        h = np.tanh(xn @ self.w1.T + self.b1)
        y = h @ self.w2 + self.b2
        ymin, ymax = self.denorm
        return 0.5 * (y + 1) * (ymax - ymin) + ymin

    def in_domain(self, bands: np.ndarray) -> np.ndarray:
        """bands: (n, 8) yansıma. Hem bant aralığında hem tanım ızgarasında mı."""
        lo, hi = self.domain[0], self.domain[1]
        ok = np.all((bands >= lo) & (bands <= hi), axis=1)
        cells = np.floor(10 * (bands - lo) / (hi - lo) + 1).astype(int)
        # SNAP hücre kimliğini tam sayıları ayraçsız birleştirerek kurar; birebir aynı anahtar
        keys = ["".join(map(str, c)) for c in cells]
        ok &= np.fromiter((k in self.grid for k in keys), bool, len(keys))
        return ok

    def predict(self, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(değer, tanım alanında mı).

        Çıkış toleransın dışındaysa değer NaN (SNAP'te "çok düşük/yüksek"), tolerans içindeyse
        sınıra çekilir. Tanım alanı denetimi SNAP'teki gibi yalnızca bayraktır: güncel (3.0)
        ızgara, ESA'nın V2.0 test kümesinin "geçerli" saydığı vakaların bir kısmını da dışarıda
        bırakacak kadar dardır; değeri silmek yerine işaretleyip tarla özetinde ayrıca tartıyoruz."""
        y = self.raw(x)
        tol = self.tolerance
        ok = np.isfinite(y) & (y >= self.out_min - tol) & (y <= self.out_max + tol)
        y = np.where(ok, np.clip(y, self.out_min, self.out_max), np.nan)
        return y, self.in_domain(x[:, :8])


@lru_cache(maxsize=None)
def load_net(variable: str, platform: str = "S2A") -> Net:
    d = os.path.join(COEFF_DIR, coeff_set(platform), variable)
    f = lambda name: _csv(os.path.join(d, f"{variable}_{name}"))
    ext = f("ExtremeCases")[0]
    grid = f("DefinitionDomain_Grid").astype(int)
    return Net(norm=f("Normalisation"), denorm=tuple(f("Denormalisation")[0]),
               w1=f("Weights_Layer1_Neurons"), b1=f("Weights_Layer1_Bias")[0],
               w2=f("Weights_Layer2_Neurons")[0], b2=float(f("Weights_Layer2_Bias")[0][0]),
               tolerance=abs(float(ext[0])), out_min=float(ext[1]), out_max=float(ext[2]),
               domain=f("DefinitionDomain_MinMax"),
               grid=frozenset("".join(map(str, row)) for row in grid))


@dataclass(frozen=True)
class Angles:
    """Derece. Bakış açıları bantların ortalaması (SNAP'teki view_*_mean)."""
    sun_zenith: float
    sun_azimuth: float
    view_zenith: float
    view_azimuth: float
    approximate: bool = False   # bakış açısı metadata'dan okunamadı, yaklaşık değer

    def cosines(self) -> tuple[float, float, float]:
        r = np.radians
        return (float(np.cos(r(self.view_zenith))), float(np.cos(r(self.sun_zenith))),
                float(np.cos(r(self.sun_azimuth - self.view_azimuth))))


@dataclass
class Biophysics:
    lai: np.ndarray
    ccc: np.ndarray     # µg/cm²
    cwc: np.ndarray     # g/cm²
    fcover: np.ndarray
    fapar: np.ndarray
    in_domain: np.ndarray   # piksel ağın tanım alanında mı (LAI ağına göre)

    def leaf_chlorophyll(self, lai_min: float) -> np.ndarray:
        """Yaprak klorofili Cab = CCC / LAI, µg/cm² yaprak. Yaprak alanı küçükken oran
        kararsızdır (paydadaki küçük hata sonucu büyütür): LAI < lai_min ise NaN."""
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(self.lai >= lai_min, self.ccc / self.lai, np.nan)

    def leaf_water(self, lai_min: float) -> np.ndarray:
        """Yaprak suyu Cw = CWC / LAI, g/cm² yaprak (eşdeğer su kalınlığı)."""
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(self.lai >= lai_min, self.cwc / self.lai, np.nan)


def compute(reflectance: dict[str, np.ndarray], angles: Angles, mask: np.ndarray,
            platform: str | None = None) -> Biophysics:
    """`reflectance`: INPUT_BANDS'in yansıma dizileri (0–1, aynı ızgarada). Yalnızca `mask`
    içindeki pikseller hesaplanır; dışı ve geçersizler NaN."""
    shape = mask.shape
    idx = np.flatnonzero(mask)
    cos = angles.cosines()
    x = np.empty((idx.size, 11), dtype="float64")
    for k, b in enumerate(INPUT_BANDS):
        x[:, k] = reflectance[b].reshape(-1)[idx]
    x[:, 8:] = cos
    finite = np.all(np.isfinite(x), axis=1)
    out = {}
    domain = np.zeros(shape, dtype=bool)
    for v in VARIABLES:
        arr = np.full(shape, np.nan, dtype="float32")
        if idx.size and finite.any():
            vals = np.full(idx.size, np.nan)
            dom = np.zeros(idx.size, dtype=bool)
            vals[finite], dom[finite] = load_net(v, coeff_set(platform)).predict(x[finite])
            arr.reshape(-1)[idx] = vals
            if v == "LAI":       # beş ağın tanım alanı aynı dosyalardan (aynı ızgara)
                domain.reshape(-1)[idx] = dom
        out[v] = arr
    return Biophysics(out["LAI"], out["LAI_Cab"], out["LAI_Cw"], out["FCOVER"], out["FAPAR"], domain)
