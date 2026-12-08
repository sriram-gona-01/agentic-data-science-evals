PRAGMA foreign_keys = ON;
CREATE TABLE pull_requests (
    scenario TEXT NOT NULL,
    pr_id INTEGER NOT NULL,
    repo TEXT NOT NULL,
    language TEXT NOT NULL,
    reviewed_on TEXT NOT NULL,
    model_version TEXT NOT NULL,
    PRIMARY KEY (scenario, pr_id)
) WITHOUT ROWID;

CREATE TABLE review_outcomes (
    scenario TEXT NOT NULL,
    pr_id INTEGER NOT NULL,
    confirmed_fix INTEGER NOT NULL CHECK (confirmed_fix IN (0, 1)),
    observed_on TEXT NOT NULL,
    PRIMARY KEY (scenario, pr_id),
    FOREIGN KEY (scenario, pr_id) REFERENCES pull_requests (scenario, pr_id)
) WITHOUT ROWID;
