"""A seeded, explicitly synthetic example with a planted regression."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from random import Random


def generate(output: Path, seed: int = 23, count: int = 24_000) -> tuple[Path, Path, Path]:
    if count < 1:
        raise ValueError("demo rows must be positive")
    output.mkdir(parents=True, exist_ok=True)
    base, cand, policy = (output / x for x in ("baseline.csv", "candidate.csv", "policy.json"))
    rng = Random(seed)
    cols = ["id", "label", "probability", "region", "device", "tier"]
    with base.open("w", encoding="utf-8", newline="") as a, cand.open("w", encoding="utf-8", newline="") as b:
        left, right = csv.writer(a), csv.writer(b)
        left.writerow(cols)
        right.writerow(cols)
        for k in range(count):
            region = "west" if rng.random() < .20 else "east"
            device = "mobile" if rng.random() < .40 else "desktop"
            tier = "new" if rng.random() < .12 else "returning"
            y = int(rng.random() < .46)
            jitter = rng.uniform(-.075, .075)
            a_true = .75 + jitter
            b_true = (.40 if region == "west" and device == "mobile" else .89) + jitter
            left.writerow((f"demo-{k:06}", y, f"{a_true if y else 1-a_true:.6f}", region, device, tier))
            right.writerow((f"demo-{k:06}", y, f"{b_true if y else 1-b_true:.6f}", region, device, tier))
    data = {"alpha": .05, "defaults": {"max_increase": .02, "min_rows": 500,
                                        "min_positives": 150, "min_negatives": 150},
            "slices": [{"name": "West", "where": {"region": "west"}},
                       {"name": "Mobile", "where": {"device": "mobile"}},
                       {"name": "West × Mobile (planted regression)",
                        "where": {"region": "west", "device": "mobile"}},
                       {"name": "New users", "where": {"tier": "new"}},
                       {"name": "Desktop", "where": {"device": "desktop"}}]}
    policy.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return base, cand, policy
