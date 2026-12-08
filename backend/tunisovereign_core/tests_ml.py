"""Documentation du module TuniSovereign-AI.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

from math import pi, sin

from django.test import SimpleTestCase

from tunisovereign_core.ml import constants
from tunisovereign_core.ml.benchmark import make_dataset, prf1, run_benchmark
from tunisovereign_core.ml.engine import analyze_series, evaluate
from tunisovereign_core.ml.forecast import forecast_deficit_24h
from tunisovereign_core.ml.zscore import detect_zscore_anomalies, rolling_zscores

COMMON_KEYS = {"is_anomaly", "severity", "score", "method",
               "forecasted_deficit_24h"}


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


class ForecastTests(SimpleTestCase):
    def test_declining_moisture_gives_positive_deficit(self):
        series = [60 - i for i in range(24)]
        self.assertGreater(forecast_deficit_24h(series), 0)

    def test_stable_high_moisture_gives_zero_deficit(self):
        self.assertEqual(forecast_deficit_24h([60] * 24), 0.0)

    def test_empty_series_gives_zero(self):
        self.assertEqual(forecast_deficit_24h([]), 0.0)


class EvaluateTests(SimpleTestCase):
    def test_output_format(self):
        self.assertTrue(COMMON_KEYS <= set(evaluate(50, 24, 12)))

    def test_normal_measure_is_not_anomaly(self):
        result = evaluate(50, 24, 12)
        self.assertFalse(result["is_anomaly"])
        self.assertEqual(result["severity"], "none")

    def test_dry_and_extreme_measure_is_anomaly(self):
        result = evaluate(20, 45, 2)
        self.assertTrue(result["is_anomaly"])
        self.assertNotEqual(result["severity"], "none")

    def test_evaluate_is_deterministic(self):
        self.assertEqual(evaluate(30, 30, 8), evaluate(30, 30, 8))

    def test_severity_values_match_model_choices(self):
        allowed = {"none", "LOW", "MEDIUM", "CRITICAL"}
        for args in [(50, 24, 12), (30, 30, 8), (20, 45, 2), (10, 50, 0)]:
            self.assertIn(evaluate(*args)["severity"], allowed)
    def test_pump_on_flow_is_not_anomaly(self):
        self.assertFalse(evaluate(50, 25, 100)["is_anomaly"])

    def test_pump_off_flow_is_not_anomaly(self):
        self.assertFalse(evaluate(45, 25, 12)["is_anomaly"])

class AnalyzeSeriesTests(SimpleTestCase):
    def test_output_format(self):
        result = analyze_series([50] * 10, [24] * 10, [12] * 10)
        self.assertTrue(COMMON_KEYS <= set(result))
        self.assertIn("anomaly_indices", result)

    def test_spike_is_detected_at_right_index(self):
        s = [50, 51, 49, 50, 52, 50, 51, 49, 50, 5, 50, 51]
        result = analyze_series(s, [24] * 12, [12] * 12)
        self.assertTrue(result["is_anomaly"])
        self.assertIn(9, result["anomaly_indices"])

    def test_empty_series(self):
        result = analyze_series([], [], [])
        self.assertFalse(result["is_anomaly"])
        self.assertEqual(result["anomaly_indices"], [])

    def test_analyze_series_is_deterministic(self):
        s = [50, 51, 49, 50, 52, 50, 51, 49, 50, 5, 50, 51] * 3
        a = analyze_series(s, [24] * 36, [12] * 36)
        b = analyze_series(s, [24] * 36, [12] * 36)
        self.assertEqual(a, b)

    def test_moisture_only_normal_series_has_no_false_positive(self):
        m = [round(50 + 5 * sin(2 * pi * i / 24), 2) for i in range(24)]
        result = analyze_series(m)
        self.assertFalse(result["is_anomaly"])
        self.assertEqual(result["anomaly_indices"], [])

    def test_moisture_only_spike_is_detected(self):
        m = [round(50 + 5 * sin(2 * pi * i / 24), 2) for i in range(24)]
        result = analyze_series(m + [10])
        self.assertTrue(result["is_anomaly"])
        self.assertEqual(result["anomaly_indices"], [24])

    def test_length_mismatch_raises_value_error(self):
        with self.assertRaises(ValueError):
            analyze_series([50] * 10, [24] * 5, [12] * 10)


class BenchmarkTests(SimpleTestCase):
    def test_benchmark_is_reproducible(self):
        self.assertEqual(run_benchmark(), run_benchmark())

    def test_dataset_contains_labelled_anomalies(self):
        nodes = make_dataset()
        total = sum(sum(n["labels"]) for n in nodes)
        self.assertGreater(total, 0)

    def test_all_methods_are_reported(self):
        self.assertEqual(set(run_benchmark()),
                         {"zscore", "forest_raw", "forest_filtered",
                          "combined"})

    def test_metrics_are_between_0_and_1(self):
        for r in run_benchmark().values():
            for key in ("precision", "recall", "f1"):
                self.assertTrue(0.0 <= r[key] <= 1.0)

    def test_filtered_forest_is_precise(self):
        self.assertGreaterEqual(
            run_benchmark()["forest_filtered"]["precision"], 0.9)

    def test_combined_recall_not_below_zscore(self):
        r = run_benchmark()
        self.assertGreaterEqual(r["combined"]["recall"],
                                r["zscore"]["recall"])

    def test_prf1_perfect_and_empty_cases(self):
        self.assertEqual(prf1([True, False], [True, False])["f1"], 1.0)
        self.assertEqual(prf1([False, False], [False, False])["f1"], 0.0)