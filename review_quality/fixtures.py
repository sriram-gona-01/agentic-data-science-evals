"""Generate deterministic CSV fixtures and load them into a fresh SQLite file."""
import csv
import random
import sqlite3
from datetime import date, timedelta
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TABLES = {
    "pull_requests": ("scenario", "pr_id", "repo", "language", "reviewed_on", "model_version"),
    "review_outcomes": ("scenario", "pr_id", "confirmed_fix", "observed_on"),
}


def generate():
    rng = random.Random(42)
    data = {table: [] for table in TABLES}
    for scenario in ("within_drop", "mix_shift", "mixed", "missing_outcomes", "stable", "no_overlap"):
        pr_id = 0
        for current in (False, True):
            for repo_index in range(6):
                for language, base_rate in (("python", 70), ("typescript", 30)):
                    size = 100
                    rate = base_rate
                    if scenario in ("mix_shift", "mixed"):
                        size = 40 if (language == "python") == current else 160
                    if scenario == "no_overlap" and (language == "python") == current:
                        continue
                    if current and language == "python" and scenario in ("within_drop", "mixed"):
                        rate -= 25
                    if current and scenario == "missing_outcomes":
                        rate -= 10
                    positives = [1] * (size * rate // 100)
                    labels = positives + [0] * (size - len(positives))
                    rng.shuffle(labels)
                    for index, label in enumerate(labels):
                        pr_id += 1
                        reviewed = date(2026, 10, 8 if current else 1) + timedelta(days=index % 7)
                        data["pull_requests"].append((
                            scenario, pr_id, f"repo-{repo_index + 1}", language,
                            reviewed.isoformat(), "v2" if current else "v1",
                        ))
                        if current and scenario == "missing_outcomes" and index % 3 == 0:
                            continue
                        data["review_outcomes"].append((
                            scenario, pr_id, label, (reviewed + timedelta(days=7)).isoformat(),
                        ))
    for table, fields in TABLES.items():
        with (ROOT / "data" / f"{table}.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(fields)
            writer.writerows(data[table])


def build(path):
    # Exclusive creation preserves an existing database, even when two builds race.
    path = Path(path)
    with path.open("xb"):
        pass
    try:
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript((ROOT / "sql/schema.sql").read_text())
            for table, fields in TABLES.items():
                with (ROOT / "data" / f"{table}.csv").open(newline="", encoding="utf-8") as handle:
                    reader = csv.reader(handle)
                    if tuple(next(reader)) != fields:
                        raise ValueError(f"Unexpected CSV columns for {table}")
                    placeholders = ", ".join("?" for _ in fields)
                    db.executemany(f"INSERT INTO {table} VALUES ({placeholders})", reader)
    except Exception:
        path.unlink()
        raise
