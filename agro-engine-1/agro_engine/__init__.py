"""agro-engine: tarla bazında sulama, uydu ve radar analizi.

Paketler:
  core       FAO-56 ET0, ürün/toprak parametreleri, su dengesi, sulama kararı (saf hesap)
  weather    Open-Meteo istemcisi
  field      tarla geometrisi ve piksel maskesi
  optical    Sentinel-2: indeksler, pus filtresi, seri, düşüş, hasar, fenoloji
  radar      Sentinel-1: ıslaklık serisi, yağmur / sulama ayrımı
  disease    hava verisinden hastalık riski
  analysis   geriye dönük sezon testi, NDVI'dan Kc
  report     grafikler ve haritalar
  cli        komut satırı (py -m agro_engine ...)
  config     bütün eşikler
"""
__version__ = "0.2.0"
