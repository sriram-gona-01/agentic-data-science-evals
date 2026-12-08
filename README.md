# Can an agent investigate a drop in review quality?

An independent proof of concept inspired by Greptile’s founding data scientist challenge. It asks whether an analytical agent can produce a conclusion a data scientist can reproduce, challenge and trust within a stated scope.

**The demo.** Confirmed-fix yield fell from **50.0% to 37.5%** across 1,200 reviewed PRs in each window. The drop came from lower yield on Python PRs within the same repositories. Changes in repo/language mix contributed **0.0 percentage points**. With no concurrent control, the evidence supports investigating the Python cohorts but cannot establish a model-version effect. [Sample investigation](examples/within_drop.md)

The same workflow detects a **24 pp** decline driven entirely by PR mix in another fixture. When outcome coverage falls to **66%**, it flags an ingestion gap and withholds a quality diagnosis. [Telemetry-gap report](examples/missing_outcomes.md)

## Run it locally

Python 3.11+ with SQLite enabled. No API key, package install or network connection is required after cloning.

```bash
git clone https://github.com/sriram-gona-01/agentic-data-science-evals.git
cd agentic-data-science-evals
python3 -m review_quality build --db demo.sqlite
python3 -m review_quality investigate --db demo.sqlite --scenario within_drop
python3 -m review_quality investigate --db demo.sqlite --scenario mix_shift --json
python3 -m review_quality evaluate
python3 -m unittest discover -v
```

The build command creates a fresh database and refuses to overwrite an existing path. Pick another filename to rebuild. Run `python3 -m review_quality generate` to regenerate the checked-in CSVs. The investigation accepts explicit dates via `--start`, `--split`, `--end` and `--as-of`.

## Architecture

```text
Synthetic CSVs → SQLite snapshot → read-only cohort SQL → investigation policy
                                                            ├─ readable summary
                                                            └─ JSON evidence + trace
Hand-specified expected outcomes ────────────────────────────→ evaluation harness
```

1. The loader builds two tables with stable keys linking PRs to outcomes. [Schema](sql/schema.sql) · [Data and metric contract](docs/data-contract.md)
2. The agent executes one parameterized SQL tool over a read-only SQLite connection. The query returns counts by window, repo, language and model version. [Cohort SQL](sql/cohorts.sql)
3. A deterministic policy checks maturity, coverage and sample support. It uses worst-case bounds on missing outcomes to decide whether a decline clears the materiality threshold, then checks strata overlap and, when supported, calculates within-stratum and mix contributions. [Investigation policy](review_quality/agent.py)
4. The report carries the exact date parameters, SQL hash, denominators, outcome bounds, versions, decision trace and supported breakdowns. The evaluator scores expected labels, counts, effect sizes, segment direction and abstention. [Ground truth](tests/ground_truth.json)

The agent is a bounded analytical workflow with a deterministic planner and renderer. The tool and JSON report provide a surface for a future agent platform integration. This implementation uses no LLM, arbitrary SQL generation or access to Greptile’s internal systems.

## Evaluation cases

| Scenario | Expected decision | Evidence |
| --- | --- | --- |
| `within_drop` | Within-stratum decline | −12.5 pp from lower Python yield |
| `mix_shift` | Mix-driven decline | −24 pp from a shift toward lower-yield PRs |
| `mixed` | Both mechanisms | −12.5 pp within strata and −16.5 pp from mix |
| `missing_outcomes` | Telemetry gap | 66% current outcome coverage |
| `stable` | No material drop | 0 pp change |
| `no_overlap` | Withhold attribution | −40 pp observed with disjoint language cohorts |

The checked-in scenarios exercise known mechanisms. Tests also cover decision boundaries, date eligibility, denominator handling, SQL parameter binding, read-only execution, preservation of existing databases and the command-line report. The evaluator exits nonzero if any fixture fails.

## What the result supports

- A confirmed fix records a linked behavior in the synthetic data. It does not measure how many production bugs would have occurred without review. Estimating that counterfactual would require a credible comparison, such as a randomized or controlled rollout with independently adjudicated outcomes.
- The fixture validates arithmetic, decision rules and abstention under known conditions. It supplies no estimate of production accuracy or robustness. The 3 pp, coverage and sample-size thresholds are demo policy choices.
- The metric can miss defects that were never surfaced and can shift with developer response behavior or how outcomes are captured. Repo/language adjustment is descriptive and leaves unobserved confounding. Repo-removal sensitivity does not quantify sampling uncertainty.
