"""FAO-56 çift katsayılı su dengesinin kitaba uygunluğu: denklem denklem ve davranış olarak.

Denklem numaraları: Allen ve ark. (1998), FAO Irrigation and Drainage Paper 56.
"""
import unittest
from datetime import date, timedelta

from agro_engine.core.crops import CROPS, adjust_for_climate, climate_term, kcb_on_day
from agro_engine.core.soils import SOILS
from agro_engine.core.water_balance import (DayInput, Field, WaterBalance, climate_adjusted, cover_fraction,
                                            evaporation_reduction, kc_max, stress_coefficient)

LOAM = SOILS["tin"]


class TestEquations(unittest.TestCase):
    def test_climate_term_eq62(self):
        self.assertEqual(climate_term(2.0, 45.0, 1.0), 0.0)                # standart iklim
        self.assertEqual(climate_term(None, None, 1.0), 0.0)               # veri yoksa standart
        # u2 = 3 m/s, RHmin = %30, h = 1 m: [0.04·1 + 0.004·15] · (1/3)^0.3
        self.assertAlmostEqual(climate_term(3.0, 30.0, 1.0), 0.10 * (1 / 3) ** 0.3, places=6)
        # geçerli aralığın dışı sınıra çekilir (u2 ≤ 6, RHmin ≥ 20)
        self.assertEqual(climate_term(12.0, 5.0, 1.0), climate_term(6.0, 20.0, 1.0))

    def test_kc_max_eq72(self):
        self.assertAlmostEqual(kc_max(0.15, 2.0, 45.0, 0.5), 1.20)
        self.assertAlmostEqual(kc_max(1.20, 2.0, 45.0, 1.0), 1.25)          # Kcb + 0.05 tabanı
        self.assertGreater(kc_max(0.5, 4.0, 25.0, 1.0), 1.2)                # kuru ve rüzgârlı

    def test_cover_fraction_eq76(self):
        self.assertEqual(cover_fraction(0.15, 1.2, 1.0), 0.0)               # Kcb = Kc_min
        h = 1.0
        expected = ((0.8 - 0.15) / (1.2 - 0.15)) ** (1 + 0.5 * h)
        self.assertAlmostEqual(cover_fraction(0.8, 1.2, h), expected)
        self.assertEqual(cover_fraction(5.0, 1.2, h), 0.99)                 # üst sınır

    def test_kr_eq74(self):
        tew, rew = LOAM.tew(), LOAM.rew
        self.assertEqual(evaporation_reduction(0.0, tew, rew), 1.0)
        self.assertEqual(evaporation_reduction(rew, tew, rew), 1.0)         # 1. evre sonu
        self.assertAlmostEqual(evaporation_reduction((tew + rew) / 2, tew, rew), 0.5)
        self.assertEqual(evaporation_reduction(tew, tew, rew), 0.0)

    def test_ks_eq84(self):
        self.assertEqual(stress_coefficient(50, 200, 100), 1.0)
        self.assertAlmostEqual(stress_coefficient(150, 200, 100), 0.5)
        self.assertEqual(stress_coefficient(200, 200, 100), 0.0)

    def test_tew_eq73_matches_table19(self):
        # Tablo 19, Ze = 0.10 m: tın için TEW 16–22 mm, REW 8–10 mm
        self.assertTrue(16 <= LOAM.tew() <= 22)
        self.assertTrue(8 <= LOAM.rew <= 10)
        for key, soil in SOILS.items():
            with self.subTest(soil=key):
                self.assertTrue(0 < soil.rew < soil.tew())

    def test_kcb_climate_adjustment_eq70(self):
        wheat = CROPS["bugday"]
        dry_windy = adjust_for_climate(wheat, (4.0, 25.0), (4.0, 25.0))
        self.assertAlmostEqual(dry_windy.kcb_mid - wheat.kcb_mid, climate_term(4.0, 25.0, wheat.height_m))
        self.assertEqual(dry_windy.kcb_end, wheat.kcb_end)                  # 0.15 < 0.45: düzeltilmez
        onion = CROPS["sogan"]                                              # Kcb_end 0.65
        self.assertNotEqual(adjust_for_climate(onion, (2, 45), (4.0, 25.0)).kcb_end, onion.kcb_end)
        self.assertEqual(adjust_for_climate(wheat, (None, None), (None, None)), wheat)

    def test_climate_adjusted_uses_mid_season_means(self):
        crop, planting = CROPS["misir"], date(2026, 5, 1)
        mid_start = crop.l_ini + crop.l_dev
        days = [DayInput(planting + timedelta(days=i), 5.0,
                         u2=4.0 if mid_start <= i < mid_start + crop.l_mid else 1.0,
                         rh_min=25.0 if mid_start <= i < mid_start + crop.l_mid else 70.0)
                for i in range(crop.season_length)]
        adj = climate_adjusted(crop, planting, days)
        self.assertAlmostEqual(adj.kcb_mid, crop.kcb_mid + climate_term(4.0, 25.0, crop.height_m))


def bare(planting=date(2026, 4, 1)):
    """Ekimden önceki çıplak toprak: Kcb = 0, buharlaşma yalnızca yüzeyden."""
    return Field(CROPS["aycicegi"], LOAM, planting)


class TestEvaporation(unittest.TestCase):
    def run_days(self, field, inputs, start):
        wb = WaterBalance(field)
        return wb.run([DayInput(start + timedelta(days=i), *x) for i, x in enumerate(inputs)])

    def test_two_stage_drying_after_rain(self):
        """Çıplak toprak ıslandıktan sonra: 1. evrede E = Kc_max·ET0, REW bitince azalır (FAO-56 Şekil 38)."""
        start = date(2026, 3, 1)
        hist = self.run_days(bare(), [(5.0, 30.0)] + [(5.0, 0.0)] * 9, start)
        self.assertFalse(hist[0].in_season)
        self.assertEqual(hist[0].kcb, 0.0)
        self.assertAlmostEqual(hist[0].evaporation, 1.2 * 5.0)              # Kr = 1, few = 1
        self.assertAlmostEqual(hist[1].evaporation, 1.2 * 5.0)              # De = 6 ≤ REW = 9
        tew, rew = LOAM.tew(), LOAM.rew
        self.assertAlmostEqual(hist[2].evaporation, 1.2 * 5.0 * (tew - 12.0) / (tew - rew))
        evap = [s.evaporation for s in hist]
        self.assertTrue(all(a >= b - 1e-9 for a, b in zip(evap, evap[1:])))   # hep azalıyor
        # tek ıslatmadan sonraki toplam buharlaşma yüzey katmanının tutabildiğini (TEW) geçemez
        self.assertLessEqual(sum(evap), tew + 1e-6)
        self.assertTrue(all(0 <= s.de <= s.tew for s in hist))

    def test_drip_wets_less_and_evaporates_less(self):
        start = date(2026, 3, 1)
        days = [(5.0, 0.0)] * 20 + [(5.0, 0.0, 20.0)] + [(5.0, 0.0)] * 5
        drip = self.run_days(Field(CROPS["aycicegi"], LOAM, date(2026, 4, 1), irrigation_fw=0.35), days, start)
        sprinkler = self.run_days(Field(CROPS["aycicegi"], LOAM, date(2026, 4, 1), irrigation_fw=1.0), days, start)
        e_drip = sum(s.evaporation for s in drip[20:])
        e_spr = sum(s.evaporation for s in sprinkler[20:])
        self.assertLess(e_drip, 0.6 * e_spr)
        self.assertLessEqual(max(s.few for s in drip[20:]), 0.35)

    def test_full_canopy_shades_the_soil(self):
        """Tam örtüde yüzey neredeyse hiç güneş görmez: buharlaşma küçük, toplam Kc ≤ Kc_max."""
        crop, planting = CROPS["misir"], date(2026, 5, 1)
        f = Field(crop, LOAM, planting)
        mid = crop.l_ini + crop.l_dev + 5
        hist = self.run_days(f, [(6.0, 10.0 if i % 3 == 0 else 0.0) for i in range(mid + 1)], planting)
        s = hist[-1]
        self.assertAlmostEqual(s.kcb, crop.kcb_mid)
        self.assertLess(s.ke, 0.1)
        for st in hist:
            self.assertLessEqual(st.kcb + st.ke, st.kc_max + 1e-9)
            self.assertLessEqual(st.ke, st.few * st.kc_max + 1e-9)


class TestRootZone(unittest.TestCase):
    def test_mass_balance_both_layers(self):
        """Kök bölgesi: giren − çıkan = açığın değişimi (Denk. 85, Dr başlangıcı 0)."""
        crop, planting = CROPS["bugday"], date(2025, 10, 25)
        rain = {i: (12.0 if i % 9 == 0 else 1.5 if i % 4 == 0 else 0.0) for i in range(240)}
        days = [DayInput(planting + timedelta(days=i), 1.0 + 4 * i / 240, rain[i],
                         30.0 if i in (200, 215) else 0.0) for i in range(240)]
        hist = WaterBalance(Field(crop, LOAM, planting, irrigation_fw=1.0)).run(days)
        water_in = sum(s.p_eff + s.irrigation for s in hist)
        water_out = sum(s.etc_adj + s.dp for s in hist)
        self.assertAlmostEqual(hist[-1].dr, water_out - water_in, delta=1e-6)
        for s in hist:
            self.assertTrue(0 <= s.dr <= s.taw)
            self.assertAlmostEqual(s.etc_adj, (s.ks * s.kcb + s.ke) * s.et0, places=9)   # Denk. 80
            self.assertAlmostEqual(s.transpiration + s.evaporation, s.etc_adj, places=9)

    def test_stress_reduces_transpiration_not_evaporation(self):
        crop, planting = CROPS["misir"], date(2026, 5, 1)
        hist = WaterBalance(Field(crop, SOILS["kumlu_tin"], planting)).run(
            [DayInput(planting + timedelta(days=i), 7.0) for i in range(100)])
        stressed = [s for s in hist if s.ks < 1]
        self.assertTrue(stressed)
        for s in stressed:
            self.assertAlmostEqual(s.transpiration, s.ks * s.kcb * s.et0, places=9)
            self.assertLess(s.etc_adj, s.etc)

    def test_table_kcb_curve(self):
        c = CROPS["bugday"]
        self.assertEqual(kcb_on_day(c, 0), c.kcb_ini)
        self.assertEqual(kcb_on_day(c, c.l_ini + c.l_dev), c.kcb_mid)
        self.assertAlmostEqual(kcb_on_day(c, c.season_length - 1), c.kcb_end, delta=0.05)
        self.assertEqual(kcb_on_day(c, c.season_length), 0.0)


class TestWinterWheatEvaporation(unittest.TestCase):
    def test_wet_winter_evaporates_more_than_dry_winter(self):
        """Kışın toprak çıplak: sık yağmurda buharlaşma yüksek, kuru haftalarda düşük.
        Tek katsayıda (Kc_ini sabit 0.7) bu fark görülmezdi."""
        crop, planting = CROPS["bugday"], date(2025, 10, 25)
        def run(rain_every):
            days = [DayInput(planting + timedelta(days=i), 1.0,
                             5.0 if rain_every and i % rain_every == 0 else 0.0) for i in range(30)]
            return WaterBalance(Field(crop, LOAM, planting, initial_evap_frac=1.0)).run(days)
        wet, dry = run(2), run(0)
        kc_wet = sum(s.kc for s in wet) / 30
        kc_dry = sum(s.kc for s in dry) / 30
        self.assertGreater(kc_wet, 0.9)       # sık ıslanan çıplak toprak: Kc, Kc_max'a (1.2) yakın
        self.assertAlmostEqual(kc_dry, crop.kcb_ini, places=6)   # kuru yüzey: yalnızca terleme

    def test_low_et0_keeps_surface_wet_longer(self):
        """FAO-56 Şekil 29: ET0 düşükken yüzey yavaş kurur, Kc_ini yüksek kalır."""
        crop, planting = CROPS["bugday"], date(2025, 10, 25)
        def mean_kc(et0):
            days = [DayInput(planting, et0, 20.0)] + [DayInput(planting + timedelta(days=i), et0)
                                                      for i in range(1, 10)]
            return sum(s.kc for s in WaterBalance(Field(crop, LOAM, planting)).run(days)) / 10
        self.assertGreater(mean_kc(1.0), mean_kc(5.0))


if __name__ == "__main__":
    unittest.main()
