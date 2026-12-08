"""Read-only tools and an evidence-gated investigation policy."""
import hashlib
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from .fixtures import ROOT

DEFAULTS = {
    "start": "2026-10-01", "split": "2026-10-08",
    "end": "2026-10-15", "as_of": "2026-10-21",
}
MIN_ROWS = 100
MIN_CELL = 30
MIN_COVERAGE = 0.95
THRESHOLD_PP = 3.0


def read_cohorts(path, parameters):
    sql = (ROOT / "sql/cohorts.sql").read_text()
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA query_only = ON")
        db.row_factory = sqlite3.Row
        rows = [dict(row) for row in db.execute(sql, parameters)]
    return rows, hashlib.sha256(sql.encode()).hexdigest()


def measure(rows):
    eligible = sum(row["eligible"] for row in rows)
    observed = sum(row["observed"] for row in rows)
    positives = sum(row["positives"] for row in rows)
    return {
        "eligible": eligible, "observed": observed, "positives": positives,
        "coverage": observed / eligible if eligible else None,
        "rate": positives / observed if observed else None,
        "rate_bounds": [positives / eligible, (positives + eligible - observed) / eligible]
        if eligible else None,
        "model_versions": sorted({row["model_version"] for row in rows}),
    }


def compare(groups, totals):
    strata = []
    for repo, language in sorted(groups["baseline"]):
        before = groups["baseline"][repo, language]
        after = groups["current"][repo, language]
        w0 = before["observed"] / totals["baseline"]["observed"]
        w1 = after["observed"] / totals["current"]["observed"]
        r0, r1 = before["rate"], after["rate"]
        strata.append({
            "repo": repo, "language": language,
            "baseline": before, "current": after,
            "within_pp": 100 * (w0 + w1) / 2 * (r1 - r0),
            "mix_pp": 100 * (r0 + r1) / 2 * (w1 - w0),
        })
    return strata


def investigate(path, scenario, **window):
    parameters = {**DEFAULTS, **window, "scenario": scenario}
    rows, sql_hash = read_cohorts(path, parameters)
    windows = {name: [r for r in rows if r["window"] == name] for name in ("baseline", "current")}
    totals = {name: measure(bucket) for name, bucket in windows.items()}
    result = {
        "metric": "confirmed_fix_yield_v1", "parameters": parameters,
        "evidence": {"query": "sql/cohorts.sql", "sha256": sql_hash, "windows": totals},
        "policy": {"min_observed_per_window": MIN_ROWS, "min_observed_per_stratum": MIN_CELL,
                   "min_outcome_coverage": MIN_COVERAGE, "material_drop_pp": THRESHOLD_PP},
        "trace": ["measure_window_volume_coverage_and_yield"],
        "status": "insufficient_data",
        "reason": "At least one window has too few mature reviewed PRs.",
    }
    if any(t["eligible"] < MIN_ROWS for t in totals.values()):
        return result
    if any(t["coverage"] < MIN_COVERAGE for t in totals.values()):
        return {**result, "status": "telemetry_gap",
                "reason": "Outcome coverage is below the decision threshold. Check outcome ingestion."}
    if any(t["observed"] < MIN_ROWS for t in totals.values()):
        return {**result, "reason": "At least one window has too few observed outcomes."}

    baseline, current = totals["baseline"], totals["current"]

    def delta(before, after):
        return round(100 * (after - before), 10)

    result["delta_pp"] = delta(baseline["rate"], current["rate"])
    lower = delta(baseline["rate_bounds"][1], current["rate_bounds"][0])
    upper = delta(baseline["rate_bounds"][0], current["rate_bounds"][1])
    result["missing_outcome_delta_bounds_pp"] = [lower, upper]
    result["trace"].append("check_drop_against_missing_outcome_bounds")
    if lower > -THRESHOLD_PP:
        return {**result, "status": "no_material_drop",
                "reason": "Even the lower missing-outcome bound is above the drop threshold."}
    if upper > -THRESHOLD_PP:
        return {**result, "status": "inconclusive",
                "reason": "Unknown outcomes could change whether the drop clears the threshold."}

    result["trace"].append("check_repo_language_overlap_and_support")
    groups = {}
    for name, bucket in windows.items():
        cells = {}
        for row in bucket:
            cells.setdefault((row["repo"], row["language"]), []).append(row)
        groups[name] = {key: measure(cell) for key, cell in cells.items()}
    if groups["baseline"].keys() != groups["current"].keys():
        return {**result, "status": "limited_overlap",
                "reason": "Some repo/language strata are absent in one window."}
    if any(cell["observed"] < MIN_CELL or cell["coverage"] < MIN_COVERAGE
           for window_cells in groups.values() for cell in window_cells.values()):
        return {**result, "status": "limited_overlap",
                "reason": "At least one shared stratum has low sample size or outcome coverage."}

    strata = compare(groups, totals)
    within = sum(row["within_pp"] for row in strata)
    mix = sum(row["mix_pp"] for row in strata)
    result["trace"].append("decompose_change_and_check_repo_sensitivity")
    repos = sorted({row["repo"] for row in rows})
    sensitivity = {}
    for repo in repos:
        remaining = {name: [r for r in bucket if r["repo"] != repo] for name, bucket in windows.items()}
        if all(remaining.values()):
            sensitivity[repo] = delta(measure(remaining["baseline"])["rate"],
                                      measure(remaining["current"])["rate"])
    contribution = Counter()
    for row in strata:
        contribution[row["language"]] += row["within_pp"]
    within_decline = round(within, 10) <= -THRESHOLD_PP
    mix_decline = round(mix, 10) <= -THRESHOLD_PP
    status = {
        (True, True): "mixed_drop", (True, False): "within_strata_drop",
        (False, True): "mix_driven_drop", (False, False): "distributed_drop",
    }[within_decline, mix_decline]
    reasons = {
        "mixed_drop": "Both within-stratum yield and changes in PR mix contributed materially.",
        "within_strata_drop": "Lower yield within comparable repo/language strata explains the drop.",
        "mix_driven_drop": "A change in the share of reviewed PRs across strata explains the material drop.",
        "distributed_drop": "A material drop is present, with neither component independently material.",
    }
    return {**result, "status": status, "reason": reasons[status], "strata": strata,
            "within_pp": within, "mix_pp": mix, "within_pp_by_language": dict(contribution),
            "leave_one_repo_out_delta_pp": sensitivity,
            "attribution": "Descriptive only. The fixture has no concurrent model control."}
