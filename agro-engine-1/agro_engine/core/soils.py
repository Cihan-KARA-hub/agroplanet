"""Toprak su tutma özellikleri, FAO-56 Tablo 19 aralıklarının orta değerleri
(θFC, θWP ve buharlaşma için REW).

θ değerleri m3/m3. Toprak analizi varsa onun değerleri kullanılmalı.
Çiftçiye sorulacak basit seçim: hafif (kumlu), orta (tınlı), ağır (killi).
"""
from __future__ import annotations

from dataclasses import dataclass


#: Buharlaşan yüzey katmanının kalınlığı, m (FAO-56: 0.10–0.15; 0.10 önerilen değer).
ZE_M = 0.10


@dataclass(frozen=True)
class Soil:
    name: str
    theta_fc: float  # tarla kapasitesi
    theta_wp: float  # solma noktası
    rew: float       # kolay buharlaşabilir su, mm (FAO-56 Tablo 19, aralık ortası)

    def taw(self, root_depth_m: float) -> float:
        """Toplam kullanılabilir su, mm (FAO-56 Denk. 82)."""
        return 1000 * (self.theta_fc - self.theta_wp) * root_depth_m

    def tew(self, ze_m: float = ZE_M) -> float:
        """Toplam buharlaşabilir su, mm (FAO-56 Denk. 73): yüzey katmanı tamamen ıslakken
        toprağın kuruyana kadar buharlaştırabileceği su."""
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

# Çiftçi arayüzündeki üç basit seçenek
SIMPLE_CHOICES = {"hafif": "kumlu_tin", "orta": "tin", "agir": "kil"}
