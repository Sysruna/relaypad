import unittest
from relaypad.gate_hook import evaluate_and_build_regression_card

class PasskAutoCardTests(unittest.TestCase):
    def test_failing_trials_emit_regression_card(self):
        res = evaluate_and_build_regression_card({"runId": "r1", "trials": [True, False, False, True], "k": 4})
        self.assertFalse(res["passed"])
        self.assertIsNotNone(res["autoCard"])
        self.assertEqual(res["autoCard"]["kind"], "regression")
