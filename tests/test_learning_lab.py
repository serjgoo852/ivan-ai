from __future__ import annotations

import unittest

from tools.learning_lab import _compare, _parse_unittest_output


class LearningLabTests(unittest.TestCase):
    def test_parse_unittest_verbose_statuses(self):
        output = (
            "test_memory (tests.test_main.BridgeTests) ... ok\n"
            "test_language (tests.test_main.BridgeTests) ... FAIL\n"
            "test_optional (tests.test_main.BridgeTests) ... skipped 'not configured'\n"
        )
        self.assertEqual(
            _parse_unittest_output(output),
            {
                "tests.test_main.BridgeTests.test_memory": "PASS",
                "tests.test_main.BridgeTests.test_language": "FAIL",
                "tests.test_main.BridgeTests.test_optional": "SKIP",
            },
        )

    def test_compare_detects_regression_and_improvement(self):
        baseline = {
            "created_at": "2026-12-03T00:00:00Z",
            "case_results": {
                "memory": "PASS",
                "language": "FAIL",
                "stable": "PASS",
            },
        }
        current = {
            "case_results": {
                "memory": "FAIL",
                "language": "PASS",
                "stable": "PASS",
                "new_case": "PASS",
            },
        }
        result = _compare(current, baseline)
        self.assertEqual(result["status"], "REGRESSION")
        self.assertEqual(result["regressions"], ["memory"])
        self.assertEqual(result["improvements"], ["language"])
        self.assertEqual(result["new_cases"], ["new_case"])
        self.assertEqual(result["removed_cases"], [])

    def test_missing_baseline_case_is_not_called_regression(self):
        result = _compare({"case_results": {"new": "PASS"}}, {})
        self.assertEqual(result["status"], "NO_REGRESSION")
        self.assertEqual(result["new_cases"], ["new"])


if __name__ == "__main__":
    unittest.main()
