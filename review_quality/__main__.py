"""Command-line entry points for fixture setup, investigation and scoring."""
import argparse
import json
import sqlite3
import tempfile
from datetime import date
from pathlib import Path

from .agent import DEFAULTS, investigate
from .evaluate import evaluate
from .fixtures import build, generate


def summary(report):
    lines = [f"## {report['status'].replace('_', ' ').capitalize()}", "", report["reason"], "",
             "| Window | Mature PRs | Observed | Confirmed fixes | Coverage | Yield |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for name, row in report["evidence"]["windows"].items():
        coverage = "—" if row["coverage"] is None else f"{row['coverage']:.1%}"
        rate = "—" if row["rate"] is None else f"{row['rate']:.1%}"
        lines.append(f"| {name} | {row['eligible']} | {row['observed']} | "
                     f"{row['positives']} | {coverage} | {rate} |")
    if "delta_pp" in report:
        lo, hi = report["missing_outcome_delta_bounds_pp"]
        lines += ["", f"Observed change **{report['delta_pp']:+.2f} pp**. "
                  f"Missing-outcome bounds **[{lo:+.2f}, {hi:+.2f}] pp**."]
    if "within_pp" in report:
        drivers = ", ".join(f"{key} {value:+.2f} pp"
                            for key, value in sorted(report["within_pp_by_language"].items()))
        lines += ["", f"Within-stratum change **{report['within_pp']:+.2f} pp**. "
                  f"PR mix change **{report['mix_pp']:+.2f} pp**.",
                  f"Within-stratum contributions by language are {drivers}."]
        sensitivity = list(report["leave_one_repo_out_delta_pp"].values())
        if sensitivity:
            lines += ["", f"Removing one repo at a time gives deltas from "
                      f"{min(sensitivity):+.2f} to {max(sensitivity):+.2f} pp."]
        lines += ["", report["attribution"]]
    p = report["parameters"]
    lines += ["", f"Scenario `{p['scenario']}`. Windows [{p['start']}, {p['split']}) "
              f"and [{p['split']}, {p['end']}). Snapshot cutoff {p['as_of']}.",
              "", "The JSON report contains query provenance and supporting counts."]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("generate", help="Regenerate the checked-in synthetic CSVs")
    setup = commands.add_parser("build", help="Build a fresh SQLite fixture")
    setup.add_argument("--db", required=True, type=Path)
    run = commands.add_parser("investigate", help="Investigate a named scenario")
    run.add_argument("--db", required=True, type=Path)
    run.add_argument("--scenario", default="within_drop")
    run.add_argument("--json", action="store_true", help="Print the full evidence report")
    for name, default in DEFAULTS.items():
        run.add_argument("--" + name.replace("_", "-"), default=default, type=date.fromisoformat)
    score = commands.add_parser("evaluate", help="Score a fresh fixture against ground truth")
    score.add_argument("--db", type=Path, help="Use an existing database instead")
    args = parser.parse_args()
    try:
        if args.command == "generate":
            generate()
        elif args.command == "build":
            build(args.db)
        elif args.command == "investigate":
            if not args.start < args.split < args.end:
                parser.error("Expected start < split < end.")
            windows = {name: getattr(args, name).isoformat() for name in DEFAULTS}
            report = investigate(args.db, args.scenario, **windows)
            print(json.dumps(report, indent=2) if args.json else summary(report))
        else:
            if args.db:
                report = evaluate(args.db)
            else:
                with tempfile.TemporaryDirectory() as directory:
                    path = Path(directory) / "eval.sqlite"
                    build(path)
                    report = evaluate(path)
            print(json.dumps(report, indent=2))
            return int(report["passed"] != report["total"])
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.exit(2, f"error: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
