"""ESA Sentinel-2 biophysical processor (SNAP S2 Toolbox, Weiss and Baret 2016), in numpy.

From the 8 Sentinel-2 bands (B03, B04, B05, B06, B07, B8A, B11, B12) and the sun/viewing
angles it derives the physical quantities of the vegetation:

    LAI      leaf area index, m² leaf / m² soil
    LAI_Cab  kanopi klorofili (CCC), µg/cm² zemin           = LAI × yaprak klorofili (Cab)
    LAI_Cw   kanopi suyu (CWC), g/cm² zemin                   = LAI × yaprak suyu (Cw)
    FCOVER   green cover fraction, 0–1
    FAPAR    fraction of light absorbed for photosynthesis, 0–1

The model is a single-hidden-layer (5 neurons, tanh) neural network trained on a broad set of vegetation
produced with a physical radiative transfer model (PROSAIL); it is not
crop-specific. The coefficients are the files ESA published (see biophys_coeffs/KAYNAK.md);
the algorithm is the same as the steps in SNAP's Java code:

  1. girdi normalizasyonu  x' = 2 (x - min) / (max - min) - 1
  2. gizli katman          h = tanh(W1 · x' + b1)
  3. output                 y' = W2 · h + b2,  y = 0.5 (y' + 1) (ymax - ymin) + ymin
  4. domain of validity: is each band within its definition range and is the 8-band reflectance in the "definition grid"
     (an approximation of the convex hull of the training set). Kept as a flag, like SNAP.
  5. extreme values: clamped to the limit within the tolerance, NaN if outside.

Validation (tests/test_biophys.py): identical to ESA's test cases within 3·10⁻⁴ for LAI, FCOVER, FAPAR
and within 0.1 µg/cm² for canopy chlorophyll. ESA's test set has NO canopy water (the
LAI_Cw_TestCases file in the repository is a copy of FAPAR's); canopy water goes through the same code path but
has not been validated by ESA either; it must not drive a decision on its own.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

COEFF_DIR = os.path.join(os.path.dirname(__file__), "biophys_coeffs")
VARIABLES = ("LAI", "LAI_Cab", "LAI_Cw", "FCOVER", "FAPAR")
#: Input order of the network: 8 bands (with Earth Search asset names) + 3 angle cosines.
INPUT_BANDS = ("green", "red", "rededge1", "rededge2", "rededge3", "nir08", "swir16", "swir22")


def coeff_set(platform: str | None) -> str:
    """ESA has only published coefficients for S2A and S2B. S2C is the orbital twin of S2A, and S2D of S2B,
    and their spectral responses are close: the coefficients of the twins are used approximately."""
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
    grid: frozenset         # cells of the definition grid (the string key in SNAP)

    def raw(self, x: np.ndarray) -> np.ndarray:
        """x: (n, 11) → the raw output of the network (no validity check)."""
        lo, hi = self.norm[:, 0], self.norm[:, 1]
        xn = 2 * (x - lo) / (hi - lo) - 1
        h = np.tanh(xn @ self.w1.T + self.b1)
        y = h @ self.w2 + self.b2
        ymin, ymax = self.denorm
        return 0.5 * (y + 1) * (ymax - ymin) + ymin

    def in_domain(self, bands: np.ndarray) -> np.ndarray:
        """bands: (n, 8) reflectance. Whether it is within both the band range and the definition grid."""
        lo, hi = self.domain[0], self.domain[1]
        ok = np.all((bands >= lo) & (bands <= hi), axis=1)
        cells = np.floor(10 * (bands - lo) / (hi - lo) + 1).astype(int)
        # SNAP builds the cell id by joining the integers without separators; exactly the same key
        keys = ["".join(map(str, c)) for c in cells]
        ok &= np.fromiter((k in self.grid for k in keys), bool, len(keys))
        return ok

    def predict(self, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(value, is it in the domain).

        If the output is outside the tolerance the value is NaN (SNAP's "too low/high"); if within the tolerance it is
        clamped to the limit. The domain check is only a flag, as in SNAP: the current (3.0)
        grid is narrow enough to also leave out some of the cases ESA's V2.0 test set counts as "valid";
        instead of deleting the value we flag it and weigh it separately in the field summary."""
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
    """Degrees. Viewing angles are the mean of the bands (view_*_mean in SNAP)."""
    sun_zenith: float
    sun_azimuth: float
    view_zenith: float
    view_azimuth: float
    approximate: bool = False   # viewing angle could not be read from the metadata, approximate value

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
    in_domain: np.ndarray   # is the pixel in the network's domain (relative to the LAI network)

    def leaf_chlorophyll(self, lai_min: float) -> np.ndarray:
        """Leaf chlorophyll Cab = CCC / LAI, µg/cm² leaf. When leaf area is small the ratio
        is unstable (a small error in the denominator inflates the result): NaN if LAI < lai_min."""
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(self.lai >= lai_min, self.ccc / self.lai, np.nan)

    def leaf_water(self, lai_min: float) -> np.ndarray:
        """Leaf water Cw = CWC / LAI, g/cm² leaf (equivalent water thickness)."""
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(self.lai >= lai_min, self.cwc / self.lai, np.nan)


def compute(reflectance: dict[str, np.ndarray], angles: Angles, mask: np.ndarray,
            platform: str | None = None) -> Biophysics:
    """`reflectance`: the reflectance arrays of INPUT_BANDS (0–1, on the same grid). Only the pixels inside `mask`
    are computed; those outside and invalid ones are NaN."""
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
            if v == "LAI":       # the domain of the five networks comes from the same files (same grid)
                domain.reshape(-1)[idx] = dom
        out[v] = arr
    return Biophysics(out["LAI"], out["LAI_Cab"], out["LAI_Cw"], out["FCOVER"], out["FAPAR"], domain)
