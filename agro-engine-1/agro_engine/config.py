"""Adjustable thresholds and constants, in one place.

The values here are general literature values or starting values tuned with the blind tests on your
fields. To change a threshold, change only here;
the command line options take their defaults from here.
"""

# ---------------------------------------------------------------- water balance and decision
HORIZON_DAYS = 2          # how many days ahead the weather forecast is looked at for the irrigation decision
RAIN_COVER_FRAC = 0.5     # if the expected rain covers this much of the deficit, irrigation is postponed
EFFECTIVE_RAIN_FRAC = 0.2  # daily rain below this fraction of ET0 is counted as ineffective

# Typical application efficiencies (should be replaced with local values)
EFFICIENCY = {"damla": 0.90, "yagmurlama": 0.75, "salma": 0.60}
# Fraction of the surface wetted by irrigation fw (FAO-56 Table 20). Rain wets everywhere (1.0).
# With drip only the area around the emitter is wetted; evaporation comes from that small area.
WETTED_FRACTION = {"damla": 0.35, "yagmurlama": 1.0, "salma": 1.0}
RAIN_FW = 1.0
KC_MIN = 0.15             # the lowest Kc of dry bare soil (FAO-56 Eq. 76, Kc_min)

# ---------------------------------------------------------------- NDVI -> Kc
NDVI_SOIL = 0.15          # bare soil NDVI (vegetation cover fraction = 0)
NDVI_FULL = 0.80          # full cover NDVI (vegetation cover fraction = 1)
KC_MAX_GAP_DAYS = 20      # if the nearest satellite observation is further than this, the table Kc is used
CLOUD_DIP = 0.15          # NDVI difference counted as a single cloud dip in the Kc series
CLOUD_DIP_WINDOW = 12

# ---------------------------------------------------------------- Sentinel-2
S2_STAC_URL = "https://earth-search.aws.element84.com/v1"
S2_COLLECTION = "sentinel-2-l2a"
S2_CACHE_DIR = ".uydu_onbellek"
# blue + aot (aerosol optical thickness): for haze and thin cloud that SCL missed.
# rededge1 = B05 (705 nm, 20 m): the chlorophyll-sensitive red edge, for NDRE.
S2_CORE_BANDS = ["blue", "red", "nir", "swir16", "rededge1", "aot", "scl"]
# Extra bands for the ESA biophysical model (B03, B06, B07, B8A, B12). If missing from an old cache,
# only these are downloaded and added to the day's file.
S2_BIOPHYS_BANDS = ["green", "rededge2", "rededge3", "nir08", "swir22"]
S2_BANDS = S2_CORE_BANDS + S2_BIOPHYS_BANDS
S2_RESAMPLING = {"swir16": "bilinear", "swir22": "bilinear", "rededge1": "bilinear", "rededge2": "bilinear",
                 "rededge3": "bilinear", "nir08": "bilinear", "aot": "bilinear", "*": "nearest"}
VALID_SCL = (4, 5)        # 4 = vegetation, 5 = bare soil; cloud/shadow/snow/water are discarded
MAX_CLOUD = 60            # scene cloud upper limit (%); the area over the field is additionally filtered per pixel
MIN_VALID = 0.6           # fraction of cloud-free pixels required for a date to count
FIELD_INSET_M = 10        # pull in from the field boundary (so that roads and neighbouring fields do not mix in)

# ESA biyofiziksel modeli (optical/biophys.py)
BIOPHYS_LAI_MIN = 1.0       # chlorophyll/water per leaf is computed only above this leaf area
BIOPHYS_MIN_DOMAIN = 0.5    # "good" confidence if at least this many of the field's pixels are in the model's domain
BIOPHYS_MIN_RATIO_PIXELS = 0.3  # sufficient fraction of leafy pixels for per-leaf values

# Crop and water assessment (analysis/assessment.py) — starting values, to be calibrated in the field
ASSESS_PRIOR_OBS = 3          # leaf change: relative to the median of how many previous clear observations
ASSESS_LAI_DROP = 0.20        # if leaf area fell by this fraction, "leaf loss"
ASSESS_CAB_DROP = 0.15        # if leaf chlorophyll fell by this fraction (without a fall in leaf area), "yellowing"
ASSESS_MIN_REFERENCE = 4      # number of unstressed clear observations needed for the water reference
ASSESS_CW_DROP = 0.15         # if leaf water is below the reference by this fraction
ASSESS_NDMI_Z = 1.5           # if NDMI is lower than expected for its greenness by this many standard deviations
ASSESS_NDMI_SIGMA_MIN = 0.02  # smallest standard deviation of the NDMI residual (prevents over-sensitivity with few observations)
ASSESS_KS_LOOKBACK_DAYS = 3   # how many days (that day and previous ones) to look at for the FAO-56 stress
NDYI_FLOWER_RISE = 0.05       # canola: flowering if the yellowness index is above the season median by this much

# Bulut maskesi (optical/cloudmask.py)
# Providers: "scl" (L2A scene classification), "fmask4" (a precomputed Fmask 4 band),
# "cloudscore" (CloudScore+ cs_cdf band). Combined with "+" ("scl+fmask4"); if ":dN" is
# appended the masked area is dilated by N pixels ("scl:d1"). Command line: --maske
CLOUD_MASK = "scl"
CLOUD_MASK_COMBINE = "all"   # "all": all must say clear (conservative) | "majority": majority (at least 3)
CLOUD_SCORE_CLEAR = 0.60     # clear if CloudScore+ cs_cdf is above this; starting value, to be calibrated
FMASK_CLEAR = (0,)           # Fmask 4 classes: 0 land, 1 water, 2 cloud shadow, 3 snow, 4 cloud, 255 no data
S2_MASK_BANDS = ["fmask", "cs_cdf"]   # bands produced externally and added to the cache (cache.attach_band)

# Time series outlier filter (optical/outliers.py)
# Measurement (16 November 2026, Amasya cache, 12 fields, 335 interior observations): after SCL + the haze filter
# it removed no observation (the deepest dip was 0.07). With an artificial cloud dip added to real series
# the detection rate: 0.10 → 26%, 0.15 → 75%, 0.20 → 92%, 0.30 → 100%; false removal ~1-2%.
# In a cloudy region such as Tanzania the thresholds must be re-tuned with hand-labelled images.
OUTLIER_FILTER = True        # False: the filter is off. Command line: --aykiri-kapali
OUTLIER_MIN_DIP = 0.10       # smallest dip depth (NDVI); the neighbours must be at least half of this higher
OUTLIER_Z = 3.5              # how many times the robust standard deviation of the residuals
OUTLIER_SIGMA_MIN = 0.03     # floor of the noise estimate (prevents over-sensitivity with few observations)
OUTLIER_MAX_GAP_DAYS = 30    # if the neighbouring observation is further than this, it is not assessed

# Pus filtresi
MAX_AOT = 0.30            # the date is hazy if the field median AOT is above this
MAX_BLUE_RISE = 0.025     # in the vegetation period, hazy if blue is this much higher than the surrounding days
MAX_BLUE = 0.18           # if blue is this bright it is snow or thick haze (bare soil ~0.05–0.12)
HAZE_WINDOW_DAYS = 20
HAZE_VEGETATED_NDVI = 0.3  # the blue-increase rule is applied only in periods above this NDVI

# Drop detection
MIN_DROP = 0.10           # smallest NDVI difference counted as a sudden drop
DROP_MAX_GAP = 20         # if the gap between two observations is longer than this, no drop is looked for
PATCHY_SPREAD = 0.10      # if the spread within the field increases by this much, the drop is "patchy"

# Fenoloji
PHENO_FRACTION = 0.5      # green-up/yellowing: this level between the baseline and the peak
PHENO_MIN_OBS = 6
PHENO_MIN_AMPLITUDE = 0.2
PHENO_DIP = 0.08          # a drop counted as a single cloud residue

# ---------------------------------------------------------------- Sentinel-1
S1_STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
S1_COLLECTION = "sentinel-1-rtc"
S1_CACHE_DIR = ".radar_onbellek"
WET_THRESHOLD_DB = 1.5    # this much above the same orbit's seasonal level = wetting
ANOMALY_WINDOW_DAYS = 30
RAIN_FOR_WET_MM = 5.0     # if there was this much rain in the days before the wetting, "rain"
RAIN_LOOKBACK_DAYS = 3
RADAR_MIN_VALID = 0.8
