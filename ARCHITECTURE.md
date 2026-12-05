# Architecture and statistical method

## Data contract

The input reader validates unique IDs, exact binary labels, finite probabilities in [0, 1], rectangular rows, unique headers, and nonempty metadata. Baseline and candidate must have the same ID and column sets, label and metadata for each ID. Exact matching avoids quietly analyzing only examples the candidate succeeded in scoring. Reports are built from a deterministic ID-sorted pairing; the input file SHA-256 digests are taken from the same byte snapshots that were parsed.

A release policy always includes Overall plus a finite list of named slices. A slice is an exact conjunction over metadata dimensions, never over labels, IDs, or predictions. The tool rejects unnamed/duplicate slices and duplicate predicates. Set the full family and maximum acceptable Brier loss increase before viewing candidate deltas. Picking slices after looking at results invalidates the report's simultaneous interpretation.

## Paired scoring

For outcome y and scalar probability p of label 1, Brier loss is (p - y)². The observation analyzed by the gate is the **within-row change** X = candidate loss − baseline loss, in [−1, 1]. Negative deltas are improvements. Working on paired changes makes the design compare the same examples rather than treating the two model scores as independent populations. Brier loss is a proper probability score; changes can reflect discrimination and calibration jointly. This tool does not decompose them.

For each sufficiently represented slice, let D be the average of its n paired changes. For independent bounded rows Hoeffding's inequality gives a two-sided tail bound of 2 exp(−nε²/2) for |D − E[X]| > ε. For a family of m predetermined scopes and total error probability α, set:

```text
ε = sqrt(2 log(2m / α) / n)
interval = [max(−1, D − ε), min(1, D + ε)]
```

The Bonferroni union bound gives at least 1 − α simultaneous coverage under the stated sampling assumptions. Scopes do **not** have to be independent, so overlapping and nested slices can appear in the same report. A subgroup estimate is conditional on membership in the predeclared predicate. The bound applies to its selected rows under independent, representative within-slice sampling, such as an IID test set. Every declared scope counts toward m even if it has inadequate coverage, so the family is not shrunk after seeing the data. Jaccard overlap is diagnostic only; it does not affect thresholds or correction.

## Decisions

1. Below the minimum total, positive, or negative count: **inconclusive**, even if the point estimate looks compelling. Brier loss itself is still defined with one class; the coverage checks encode a separate release policy.
2. If covered and the lower interval bound exceeds the allowed increase: **fail**.
3. If covered and the upper bound is at or below the allowed increase: **pass**.
4. Otherwise **inconclusive**. Absence of demonstrated harm is not evidence of being within tolerance.

A fail overrides an inconclusive result at the release level. Otherwise any inconclusive result blocks a pass. Choose application-specific tolerances and minimum counts based on consequences and coverage needs; the demo values are illustrative, not defaults that guarantee a useful real deployment decision.

## Files and limits

- `policy.py` validates manifests and defines immutable scopes.
- `inputs.py` validates and pairs snapshots.
- `analyze.py` computes coverage, paired loss, simultaneous bounds, status, and slice overlap.
- `report.py` produces self-contained HTML with no external assets or JavaScript.
- `cli.py` runs the pipeline and writes JSON/HTML with per-file atomic replacement. The two files are not a transactional bundle.

The conservative bound can need substantial sample sizes for small effects. Dependence from repeated users or a temporal stream, selective sampling, model tuning against the test set, or repeated looks at results is not corrected. Use an independent held-out set and, for clustered/temporal evaluations, an appropriate design with a separate analysis. This implementation loads both prediction sets and slice memberships in memory and is sized for modest local audits, not a streaming production pipeline.
