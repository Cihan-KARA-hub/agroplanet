# ESA Sentinel-2 biyofiziksel işlemci katsayıları

Kaynak: ESA SNAP Sentinel-2 Toolbox, `s2tbx-biophysical/src/main/resources/auxdata/3_0`
(https://github.com/senbox-org/s2tbx, commit 33f36f1, 2023-04-25).

Yöntem: Weiss, M., Baret, F. (2016). S2ToolBox Level 2 products: LAI, FAPAR, FCOVER.
Version 1.1. INRA (ATBD).

Depo GPL-3.0 lisanslıdır. Bu klasör yalnızca sayısal katsayıları içerir; algoritma
`agro_engine/optical/biophys.py` içinde bağımsız olarak yazılmıştır. Ürün olarak
dağıtmadan (ör. yazılımın kendisini müşteriye vermeden) önce lisans durumu
hukuken teyit edilmelidir.

Birimler (çıkış aralıklarından ve ATBD'den): LAI m²/m²; LAI_Cab µg/cm² (zemin
alanı başına kanopi klorofili); LAI_Cw g/cm² (kanopi suyu); FCOVER, FAPAR 0–1.
