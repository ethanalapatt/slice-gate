# SliceGate résumé evidence

## Verified artifact claims

- Python CLI compares binary classifier probability CSVs paired by ID; rejects missing pairs, inconsistent metadata/labels, duplicate IDs and invalid scores.
- Configurable coverage checks and Brier-delta release decisions use two-sided Hoeffding bounds with a Bonferroni family correction over predeclared, potentially overlapping slices. PASS, FAIL, invalid input, and inconclusive have distinct exit codes.
- Generates offline HTML with an interval plot, overlap audit and score table, plus machine-readable JSON with per-scope evidence and input SHA-256 digests.
- **22 local unittest cases passed** on Python 3.12.16, covering exact pairing, numerical behavior, scope overlap, malformed inputs, input-preservation checks, and all four CLI exits.
- On the default **24,000 paired synthetic rows** (seed 23, six scopes), overall Brier fell from **0.06417 to 0.04212**. The planted West × Mobile slice (n = **1,944**) worsened by **+0.29799**; its 95% simultaneous interval **[+0.22290, +0.37308]** exceeded the +0.02 limit, so the release failed. See [recorded output](examples/demo-report.json).
- CLI reanalysis of the generated CSVs reproduced the saved report's analysis and byte-identical HTML. The small differences in JSON metadata are documented by the demo flag.

## Safe project-centered phrasing

“SliceGate compares paired classifier predictions across predetermined and overlapping slices. It uses simultaneous Brier change intervals and coverage checks to turn uncertain results into an explicit release outcome, with JSON and offline HTML reports.”

“On a 24,000-row synthetic demonstration, SliceGate blocked a planted subgroup regression despite an aggregate Brier-score improvement.”

No claims are verified about model training, production monitoring, commercial users, real-world validation, measured performance improvements, remote CI runs, or individual independent authorship. Multiple-testing protection assumes the scope family is fixed in advance and evaluation rows are appropriately independent.
