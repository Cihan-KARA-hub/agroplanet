"""agro-engine: per-field irrigation, satellite and radar analysis.

Paketler:
  core       FAO-56 ET0, crop/soil parameters, water balance, irrigation decision (pure computation)
  weather    Open-Meteo istemcisi
  field      field geometry and pixel mask
  optical    Sentinel-2: indices, haze filter, series, drops, damage, phenology
  radar      Sentinel-1: wetness series, rain / irrigation separation
  disease    disease risk from weather data
  analysis   retrospective season test, Kc from NDVI
  report     grafikler ve haritalar
  cli        command line (py -m agro_engine ...)
  config     all thresholds
"""
__version__ = "0.2.0"
