"""Pure computation: FAO-56 ET0, crop and soil parameters, water balance, irrigation decision.
It knows nothing about files, the network or charts."""
from .crops import CROPS, Crop
from .soils import SOILS, Soil
from .water_balance import DayInput, DayState, Field, WaterBalance
