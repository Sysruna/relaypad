# SPDX-License-Identifier: Apache-2.0
"""Auto-emit regression card payload when evaluate_four_gates fails pass^k."""
from __future__ import annotations
from typing import Any
from relaypad.evals import evaluate_four_gates

def evaluate_and_build_regression_card(payload: dict[str, Any]) -> dict[str, Any]:
    score = evaluate_four_gates(payload)
    passed = bool(score.get("overallPass", score.get("passed", False)))
    card = None
    if not passed:
        card = {
            "kind": "regression",
            "severity": "P1",
            "title": f"Auto regression gate failure: {payload.get('runId', 'unknown')}",
            "gateResult": score,
        }
    return {"passed": passed, "score": score, "autoCard": card}
