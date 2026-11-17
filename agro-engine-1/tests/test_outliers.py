"""Time series outlier filter: a temporary dip is removed, permanent events are kept."""
import unittest
from datetime import date, timedelta

try:
    import numpy as np  # noqa: F401
    from agro_engine.optical.outliers import flag_outliers
    from agro_engine.optical.series import Observation, outlier_days
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

START = date(2026, 4, 1)


def series(values, step=5, days=None):
    out = []
    for i, v in enumerate(values):
        d = days[i] if days else START + timedelta(days=i * step)
        out.append(Observation(d, 1.0, ndvi=v, ndmi=0.3, ndvi_p10=v - 0.02, ndvi_p90=v + 0.02, ndre=0.3))
    return out


def flagged_idx(obs):
    return [i for i, o in enumerate(obs) if o.outlier]


@unittest.skipUnless(HAVE, "numpy kurulu değil")
class OutlierTest(unittest.TestCase):
    def test_single_cloud_dip_removed(self):
        obs = series([0.70, 0.75, 0.80, 0.42, 0.82, 0.83, 0.82])
        days = flag_outliers(obs)
        self.assertEqual(days, [obs[3].day])
        self.assertEqual(flagged_idx(obs), [3])
        self.assertIsNone(obs[3].ndvi)
        self.assertIsNone(obs[3].ndre)                       # all indices are blanked
        self.assertFalse(obs[3].usable)
        self.assertIn("aykırı", obs[3].note)
        self.assertEqual(outlier_days(obs), {obs[3].day})
        self.assertEqual(obs[2].ndvi, 0.80)                  # neighbours are untouched

    def test_persistent_drop_is_kept(self):                  # hail: stays low after the drop too
        obs = series([0.80, 0.82, 0.81, 0.45, 0.43, 0.44, 0.42])
        self.assertEqual(flag_outliers(obs), [])
        self.assertTrue(all(o.usable for o in obs))

    def test_harvest_senescence_and_greenup_are_kept(self):
        harvest = series([0.80, 0.78, 0.50, 0.20, 0.18, 0.17])
        senescence = series([0.85, 0.84, 0.80, 0.68, 0.45, 0.25, 0.18])
        greenup = series([0.15, 0.18, 0.30, 0.55, 0.75, 0.85, 0.88])
        for obs in (harvest, senescence, greenup):
            self.assertEqual(flag_outliers(obs), [])

    def test_two_consecutive_cloudy_days(self):
        obs = series([0.80, 0.82, 0.38, 0.47, 0.83, 0.84])
        flag_outliers(obs)
        self.assertEqual(flagged_idx(obs), [2, 3])

    def test_small_dip_is_noise(self):
        obs = series([0.80, 0.82, 0.76, 0.83, 0.81])
        self.assertEqual(flag_outliers(obs), [])

    def test_first_and_last_observation_not_evaluated(self):
        obs = series([0.30, 0.80, 0.82, 0.81, 0.35])
        self.assertEqual(flag_outliers(obs), [])

    def test_gap_too_long_not_evaluated(self):
        days = [START, START + timedelta(days=5), START + timedelta(days=60), START + timedelta(days=65)]
        obs = series([0.80, 0.82, 0.40, 0.83], days=days)
        self.assertEqual(flag_outliers(obs), [])             # 55-day gap: it is not known whether it is a dip

    def test_unusable_observations_are_skipped_not_bridged_wrongly(self):
        obs = series([0.80, 0.82, 0.81, 0.40, 0.82, 0.81])
        obs[2].clear_indices()                               # the haze filter already blanked this day
        flag_outliers(obs)
        self.assertEqual(flagged_idx(obs), [3])

    def test_spike_up_only_with_side_both(self):
        vals = [0.50, 0.52, 0.51, 0.85, 0.53, 0.52]
        self.assertEqual(flag_outliers(series(vals)), [])
        obs = series(vals)
        self.assertEqual(flag_outliers(obs, side="both"), [obs[3].day])

    def test_noisy_series_does_not_over_flag(self):
        rng = np.random.default_rng(7)
        vals = list(np.clip(0.75 + rng.normal(0, 0.02, 30), 0, 1))
        self.assertEqual(flag_outliers(series(vals)), [])

    def test_too_short_series(self):
        self.assertEqual(flag_outliers(series([0.8, 0.4])), [])
        self.assertEqual(flag_outliers([]), [])


if __name__ == "__main__":
    unittest.main()
