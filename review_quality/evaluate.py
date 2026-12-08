"""Score reports against independently specified fixture expectations."""
import json
from math import isclose

from .agent import investigate
from .fixtures import ROOT


def evaluate(path):
    cases = json.loads((ROOT / "tests/ground_truth.json").read_text())
    results = []
    for scenario, expected in cases.items():
        report = investigate(path, scenario)
        failures = []
        if report["status"] != expected["status"]:
            failures.append(f"status: expected {expected['status']}, got {report['status']}")
        for window in ("baseline", "current"):
            counts = report["evidence"]["windows"][window]
            for key, value in zip(("eligible", "observed", "positives"), expected[window]):
                if value is not None and value != counts[key]:
                    failures.append(f"{window}.{key}: expected {value}, got {counts[key]}")
        for metric in ("delta_pp", "within_pp", "mix_pp"):
            actual = report.get(metric)
            if metric in expected:
                if actual is None or not isclose(actual, expected[metric], abs_tol=1e-8):
                    failures.append(f"{metric}: expected {expected[metric]}, got {actual}")
            elif actual is not None:
                failures.append(f"{metric}: expected abstention, got {actual}")
        if "lead_language" in expected:
            contribution = report.get("within_pp_by_language", {})
            actual = min(contribution, key=contribution.get, default=None)
            if actual != expected["lead_language"]:
                failures.append(f"lead_language: expected {expected['lead_language']}, got {actual}")
        results.append({"scenario": scenario, "status": report["status"], "failures": failures})
    return {"passed": sum(not case["failures"] for case in results), "total": len(results),
            "cases": results}
