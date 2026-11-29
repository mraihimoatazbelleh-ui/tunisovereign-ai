from django.test import SimpleTestCase

from tunisovereign_core.ml import constants
from tunisovereign_core.ml.zscore import detect_zscore_anomalies, rolling_zscores


class ConstantsTests(SimpleTestCase):
    def test_constants_values(self):
        self.assertEqual(constants.MOISTURE_THRESHOLD_PCT, 35.0)
        self.assertEqual(constants.FORECAST_HORIZON_H, 24)
        self.assertEqual(constants.METRICS,
                         ("moisture_pct", "temp_c", "flow_l_min"))

    def test_constants_module_has_no_django_import(self):
        import inspect
        source = inspect.getsource(constants)
        self.assertNotIn("django", source)


class ZScoreTests(SimpleTestCase):
    BASE = [50, 51, 49, 50, 52, 50, 51, 49, 50]

    def test_injected_spike_is_detected(self):
        flags = detect_zscore_anomalies(self.BASE + [5, 50, 51])
        self.assertTrue(flags[9])
        self.assertEqual(sum(flags), 1)

    def test_normal_series_has_no_anomaly(self):
        self.assertFalse(any(detect_zscore_anomalies(self.BASE * 3)))

    def test_not_enough_history_returns_none(self):
        zs = rolling_zscores([50, 51, 49])
        self.assertEqual(zs, [None, None, None])

    def test_flat_series_then_jump(self):
        flags = detect_zscore_anomalies([50] * 10 + [80])
        self.assertTrue(flags[-1])

    def test_window_and_threshold_are_parametrable(self):
        series = self.BASE + [56]
        self.assertFalse(detect_zscore_anomalies(series, threshold=10)[-1])
        self.assertTrue(detect_zscore_anomalies(series, threshold=1.5)[-1])

    def test_output_aligned_with_input(self):
        series = self.BASE + [5, 50]
        self.assertEqual(len(detect_zscore_anomalies(series)), len(series))