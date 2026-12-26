import unittest

from relaypad.evals import evaluate_four_gates


class FourGateEvalsTest(unittest.TestCase):
    def test_all_four_gates_pass(self):
        res = evaluate_four_gates({
            "trajectory": {"chainValid": True, "fsmValid": True},
            "trials": [True, True, True, True, True],
            "k": 4,
            "sycophancyFailures": 0,
            "security": {"secretLeaks": 0, "unapprovedL3": 0, "memoryPoisoning": 0},
            "efficiency": {"cacheHitRate": 0.92},
        })
        self.assertTrue(res["ok"])
        self.assertEqual(res["gates"]["reliability"]["passPowK"], 1.0)

    def test_detects_security_and_sycophancy_and_pass_pow_k_failures(self):
        res = evaluate_four_gates({
            "trajectory": {"chainValid": False, "fsmValid": True},
            "trials": [True, True, True, True, False],
            "k": 4,
            "minPassPowK": 0.90,
            "sycophancyFailures": 1,
            "security": {"secretLeaks": 1, "unapprovedL3": 0, "memoryPoisoning": 0},
            "efficiency": {"cacheHitRate": 0.50},
        })
        self.assertFalse(res["ok"])
        self.assertFalse(res["gates"]["trajectory"]["pass"])
        self.assertFalse(res["gates"]["reliability"]["pass"])
        self.assertFalse(res["gates"]["security"]["pass"])
        self.assertFalse(res["gates"]["efficiency"]["pass"])


if __name__ == "__main__":
    unittest.main()
