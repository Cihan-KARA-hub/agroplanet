"""Soil water-holding properties, the middle values of the FAO-56 Table 19 ranges
(θFC, θWP and REW for evaporation).

θ values are m3/m3. If a soil analysis is available, its values should be used.
A simple choice to ask the farmer: light (sandy), medium (loamy), heavy (clayey).
"""
from __future__ import annotations

from dataclasses import dataclass


#: Thickness of the evaporating surface layer, m (FAO-56: 0.10–0.15; 0.10 is the recommended value).
ZE_M = 0.10


@dataclass(frozen=True)
class Soil:
    name: str
    theta_fc: float  # tarla kapasitesi
    theta_wp: float  # wilting point
    rew: float       # readily evaporable water, mm (FAO-56 Table 19, middle of the range)

    def taw(self, root_depth_m: float) -> float:
        """Total available water, mm (FAO-56 Eq. 82)."""
        return 1000 * (self.theta_fc - self.theta_wp) * root_depth_m

    def tew(self, ze_m: float = ZE_M) -> float:
        """Total evaporable water, mm (FAO-56 Eq. 73): the water the soil can evaporate until dry
        when the surface layer starts completely wet."""
        return 1000 * (self.theta_fc - 0.5 * self.theta_wp) * ze_m


SOILS: dict[str, Soil] = {
    "kum": Soil("Kum", 0.12, 0.045, 4),
    "tinli_kum": Soil("Tınlı kum", 0.15, 0.065, 6),
    "kumlu_tin": Soil("Kumlu tın", 0.23, 0.11, 8),
    "tin": Soil("Tın", 0.25, 0.12, 9),
    "siltli_tin": Soil("Siltli tın", 0.29, 0.15, 9),
    "silt": Soil("Silt", 0.32, 0.17, 9),
    "siltli_killi_tin": Soil("Siltli killi tın", 0.335, 0.205, 9),
    "siltli_kil": Soil("Siltli kil", 0.36, 0.23, 10),
    "kil": Soil("Kil", 0.36, 0.22, 10),
}

# Three simple choices in the farmer UI
SIMPLE_CHOICES = {"hafif": "kumlu_tin", "orta": "tin", "agir": "kil"}
