"""Decision logic of the crop and water assessment (with synthetic observations)."""
import unittest
from datetime import date, timedelta

from agro_engine.analysis.assessment import assess_season
from agro_engine.core.crops import CROPS
from agro_engine.optical.series import Observation

PLANTING = date(2026, 4, 20)
CORN = CROPS["misir"]
WHEAT = CROPS["bugday"]          # no attention period: the general decision logic is tested here


def obs(i, lai=3.0, cab=45.0, cw=0.018, ndvi=0.8, ndmi=0.4, ndyi=0.0, low=False):
    return Observation(PLANTING + timedelta(days=i), 1.0, ndvi=ndvi, ndmi=ndmi, lai=lai, cab=cab, cw=cw,
                       ndyi=ndyi, bio_low_confidence=low)


def run(series, ks=None, crop=WHEAT, senescence=None):
    ks = ks or {}
    days = {PLANTING + timedelta(days=i): ks.get(i, 1.0) for i in range(crop.season_length)}
    return {a.day: a for a in assess_season(series, days, crop, PLANTING,
                                             PLANTING + timedelta(days=crop.season_length - 1), senescence)}


def healthy(days):
    # unstressed reference: let greenness and NDMI change slightly together (so that it can be fitted correctly)
    return [obs(i, ndvi=0.78 + 0.01 * (k % 3), ndmi=0.38 + 0.01 * (k % 3)) for k, i in enumerate(days)]


class TestCanopy(unittest.TestCase):
    def test_yellowing_vs_leaf_loss(self):
        base = healthy([60, 65, 70])
        r = run(base + [obs(75, cab=33.0)])
        self.assertEqual(r[PLANTING + timedelta(days=75)].canopy, "sararma")      # leaves present, chlorophyll fell
        r = run(base + [obs(75, lai=2.0, cab=44.0)])
        self.assertEqual(r[PLANTING + timedelta(days=75)].canopy, "yaprak_kaybi")
        r = run(base + [obs(75)])
        self.assertEqual(r[PLANTING + timedelta(days=75)].canopy, "normal")

    def test_few_leaves_not_evaluated(self):
        r = run([obs(10, lai=0.4, cab=None)])
        self.assertEqual(r[PLANTING + timedelta(days=10)].skipped, "az_yaprak")


class TestWater(unittest.TestCase):
    def setUp(self):
        self.base = healthy([55, 60, 65, 70, 75])
        self.d80, self.d85 = PLANTING + timedelta(days=80), PLANTING + timedelta(days=85)
        self.dry = [obs(80, cw=0.013, ndmi=0.25), obs(85, cw=0.012, ndmi=0.24)]

    def test_two_independent_signals_give_high_confidence_stress(self):
        ks = {i: 0.7 for i in range(78, 90)}
        r = run(self.base + self.dry, ks)
        self.assertEqual(r[self.d80].water, "su_stresi")
        self.assertEqual(r[self.d80].confidence, "orta")          # only one observation so far
        self.assertEqual(r[self.d85].confidence, "yuksek")        # two consecutive observations

    def test_satellite_dry_but_soil_ok_means_check_field(self):
        r = run(self.base + self.dry)
        self.assertEqual(r[self.d80].water, "kontrol")

    def test_soil_stress_but_plant_ok_means_model_too_dry(self):
        r = run(self.base + [obs(80)], {i: 0.7 for i in range(78, 90)})
        self.assertEqual(r[self.d80].water, "model_kuru")

    def test_needs_enough_unstressed_reference(self):
        r = run(healthy([60, 65]) + self.dry)
        self.assertIsNone(r[self.d80].water)
        self.assertEqual(r[self.d80].details["su"], "referans_yetersiz")

    def test_no_water_assessment_after_senescence(self):
        r = run(self.base + self.dry, senescence=PLANTING + timedelta(days=78))
        self.assertEqual(r[self.d80].skipped, "sararma_sonrasi")


class TestCropCautions(unittest.TestCase):
    def test_canola_flowering_is_not_stress(self):
        canola = CROPS["kanola"]
        series = [obs(i, ndyi=0.0) for i in range(150, 200, 5)] + [obs(205, lai=2.0, cab=30.0, ndyi=0.12)]
        r = run(series, crop=canola)
        self.assertEqual(r[PLANTING + timedelta(days=205)].skipped, "ciceklenme")

    def test_maize_tassel_window(self):
        mid = CORN.l_ini + CORN.l_dev
        r = run([obs(mid + 3)], crop=CORN)
        self.assertEqual(r[PLANTING + timedelta(days=mid + 3)].skipped, "puskul")
        self.assertIsNone(r.get(PLANTING + timedelta(days=mid + 3)).water)


if __name__ == "__main__":
    unittest.main()
