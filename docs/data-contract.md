# Data and metric contract

## Dataset

The two versioned CSVs contain 13,200 synthetic reviewed PRs across six independent scenarios. Scenario labels partition the fixture and select a dataset at runtime. The decision policy uses SQL results to infer the case outcome. The generator uses a fixed seed and exact cell counts, with shuffled labels and deterministic missingness.

| Table | Grain and key | Fields and invariants |
| --- | --- | --- |
| `pull_requests` | One eligible review event per synthetic PR, keyed by `(scenario, pr_id)) | `reviewed_on` is the review date in UTC, formatted YYYY-MM-DD. `repo` and `language` identify the stratum. `model_version` is the version observed on that review. |
| `review_outcomes` | At most one terminal outcome per reviewed PR, same composite key | `confirmed_fix` is 1 for a review-linked fix or 0 for an observed negative outcome. `observed_on` is the date the terminal label is available. Missing rows represent unknown outcome status. |

The fixture assumes one already-canonical review per PR. A production ingestion layer would need to deduplicate repeated reviews and link findings, commits and adjudication to a terminal PR outcome. In the fixture the generator directly supplies that terminal label. The SQL admits only labels available from review day through day seven inclusive and ignores pre-review and late outcomes. Real event and ingestion timestamps would be needed to replay historical snapshots faithfully.

## Metric and eligibility

**Confirmed-fix yield v1** is reviewed PRs with at least one confirmed review-linked fix within seven days divided by mature reviewed PRs with an observed outcome. A PR with multiple fixes contributes one positive. Dates define half-open baseline and current review windows. A PR is mature when review date plus seven days is on or before the snapshot cutoff. The SQL keeps every mature PR through a left join to outcomes, including unknown outcomes.

**Coverage** is observed outcomes divided by mature reviewed PRs. **Worst-case yield bounds** divide confirmed positives by all mature PRs for the lower bound and count every unknown as positive for the upper bound. The change interval subtracts the largest plausible baseline rate from the smallest current rate and vice versa. These are missing-data bounds. Sampling uncertainty requires a separate analysis.

The default baseline is October 1–7, 2026. The current window is October 8–14, 2026. The snapshot cutoff is October 21, 2026. Coverage below 95% blocks a quality conclusion. A window needs 100 mature PRs and 100 observed outcomes. The workflow calls a decline material at 3 percentage points. When worst-case bounds straddle that decision boundary, it abstains.

## Mix and within-stratum change

Within each repo/language stratum, let `w0` and `w1` be its shares of observed outcomes in the two windows and `r0` and `r1` its measured yields.

- Within contribution is `(w0 + w1) / 2 × (r1 − r0)`.
- Mix contribution is `(r0 + r1) / 2 × (w1 − w0)`.
- Summing both components over all strata exactly recovers the observed rate difference, up to floating-point rounding.

Every stratum must appear in both windows and clear 30 observed PRs and 95% coverage per window. The decomposition uses observed labels and can shift under selective missingness even if the overall decline is robust to missing labels. Removing one repo at a time shows how the aggregate change depends on individual repos. This sensitivity check does not provide a confidence interval. Repo/language adjustment leaves possible confounding from PR difficulty, reviewer behavior, release timing and other unmeasured variables.
