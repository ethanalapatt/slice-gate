# SliceGate

**A release check for model regressions that hide in the average.** Compare probabilities from two binary classifiers on the same evaluation rows. Require evidence for release both overall and on the slices you decide to protect.

## Quick start

Python 3.10+, standard library only. Open the [example HTML report](examples/demo-report.html) locally for a preview.

```bash
python -m slicegate demo --output results/demo
```

The demo is supposed to return **exit 1**. It generates data, detects an intentionally planted regression, and still writes `results/demo/report.html` and `results/demo/report.json`. No model, service, API key, or download is needed. To install the `slicegate` entry point, use `python -m pip install .`.

## Bring your own predictions

Provide two UTF-8 CSV files with `id,label,probability` and optional metadata columns. The probability means **probability of label 1**, not the score for whichever label the classifier picked. IDs must match exactly across the two files; order and column order may differ. Labels and metadata must match per ID. Example:

```csv
id,label,probability,region,device
c1,1,0.73,west,mobile
c2,0,0.11,east,desktop
```

Declare slices, risk tolerance, and support requirements before comparing. Predicates are exact metadata equalities joined with AND. The example below adds two scopes to the always-present Overall scope. Per-scope limits can override the defaults; omitted fields inherit the defaults.

```json
{
  "alpha": 0.05,
  "defaults": {
    "max_increase": 0.02,
    "min_rows": 500,
    "min_positives": 150,
    "min_negatives": 150
  },
  "slices": [
    {"name": "Mobile", "where": {"device": "mobile"}},
    {"name": "West × Mobile", "where": {"region": "west", "device": "mobile"}}
  ]
}
```

```bash
python -m slicegate compare \
  --baseline baseline.csv --candidate candidate.csv \
  --policy policy.json --output results/release-42
```

The HTML report includes an interval plot, support counts, gate explanations, and a slice-overlap audit. The JSON includes enough settings and raw-file SHA-256 digests to associate a decision with its inputs. Reports do not include individual IDs, labels or scores. They do include user-declared slice names and values; don’t put sensitive values in a policy you intend to share.

| Exit | Meaning |
|---|---|
| 0 | All configured scopes meet their release limits |
| 1 | At least one sufficiently supported scope exceeds its allowed deterioration |
| 2 | Invalid input or an I/O failure |
| 3 | No demonstrated regression, but at least one scope lacks evidence to pass |

## What the demo found

24,000 synthetic pairs, seed 23; six scopes and 95% simultaneous interval coverage under the independence and fixed-policy assumptions. Positive Brier change means worse model probabilities.

| Scope | Rows | Baseline Brier | Candidate Brier | Change | Simultaneous interval | Decision |
|---|---:|---:|---:|---:|---|---|
| Overall | 24,000 | 0.06417 | 0.04212 | −0.02205 | [−0.04342, −0.00068] | Pass |
| West × Mobile | 1,944 | 0.06475 | 0.36274 | +0.29799 | [+0.22290, +0.37308] | Fail |

The overall improvement did not override the slice failure. The demo is constructed from known labels and probability ranges; it illustrates a failure mode, not real-world model performance. See the [saved demo output](examples/demo-report.json), [method](ARCHITECTURE.md), and [verified evidence](RESUME_EVIDENCE.md).

```bash
python -m unittest discover -s tests -v
```

AI was used to help architect and build this project.
