WITH eligible AS (
    SELECT p.*, CASE WHEN reviewed_on < :split THEN 'baseline'
                    ELSE 'current' END AS window
    FROM pull_requests p
    WHERE scenario = :scenario
      AND reviewed_on >= :start AND reviewed_on < :end
      AND date(reviewed_on, '+7 days') <= :as_of
)
SELECT p.window, p.repo, p.language, p.model_version,
       COUNT(*) AS eligible,
       COUNT(o.pr_id) AS observed,
       COALESCE(SUM(o.confirmed_fix), 0) AS positives
FROM eligible p
LEFT JOIN review_outcomes o
  ON o.scenario = p.scenario AND o.pr_id = p.pr_id
 AND o.observed_on >= p.reviewed_on
 AND o.observed_on <= date(p.reviewed_on, '+7 days')
GROUP BY p.window, p.repo, p.language, p.model_version
ORDER BY p.window, p.repo, p.language, p.model_version;
