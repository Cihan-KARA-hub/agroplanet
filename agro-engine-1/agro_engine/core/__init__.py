"""Saf hesaplama: FAO-56 ET0, ürün ve toprak parametreleri, su dengesi, sulama kararı.
Dosya, ağ ya da grafik bilmez."""
from .crops import CROPS, Crop
from .soils import SOILS, Soil
from .water_balance import DayInput, DayState, Field, WaterBalance
