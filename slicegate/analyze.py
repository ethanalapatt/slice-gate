"""Paired Brier deltas and simultaneous conservative release intervals."""
from __future__ import annotations

from dataclasses import asdict
from itertools import combinations
import math

from .inputs import Dataset
from .policy import Policy

PASS, FAIL, INCONCLUSIVE = "PASS", "FAIL", "INCONCLUSIVE"
STATUS_CODES = {PASS: 0, FAIL: 1, INCONCLUSIVE: 3}


def radius(n: int, alpha: float, scopes: int) -> float:
    """Two-sided Hoeffding, union-bounded across the entire configured family.

    A paired Brier loss difference lies in [-1, 1]. Compute in log-space
    so even a very small confidence alpha cannot overflow the ratio.
    """
    if n < 1 or scopes < 1 or not 0 < alpha < 1:
        raise ValueError("invalid interval arguments")
    return math.sqrt(2 * (math.log(2 * scopes) - math.log(alpha)) / n)


def evaluate(dataset: Dataset, policy: Policy) -> dict:
    column_index = {s: i for i, s in enumerate(dataset.columns)}
    active: list[tuple[tuple[int, str], ...]] = []
    for scope in policy.scopes:
        missing = [key for key, _ in scope.where if key not in column_index]
        if missing:
            raise ValueError(f"scope {scope.name!r} uses unknown metadata column {missing[0]!r}")
        active.append(tuple((column_index[key], value) for key, value in scope.where))

    groups: list[list[int]] = [[] for _ in policy.scopes]
    losses: list[tuple[float, float]] = []
    for i, row in enumerate(dataset.pairs):
        losses.append(((row.baseline - row.y) ** 2, (row.candidate - row.y) ** 2))
        for group, predicate in zip(groups, active):
            if all(row.metadata[j] == value for j, value in predicate):
                group.append(i)

    m = len(policy.scopes)
    results = []
    for scope, group in zip(policy.scopes, groups):
        limits = scope.limits
        n = len(group)
        pos = sum(dataset.pairs[i].y for i in group)
        neg = n - pos
        coverage = {"rows": n, "positives": pos, "negatives": neg}
        gaps = [f"{key}: {val} < {minimum}" for key, val, minimum in
                (("rows", n, limits.min_rows), ("positives", pos, limits.min_positives),
                 ("negatives", neg, limits.min_negatives)) if val < minimum]
        base = cand = delta = interval = None
        if n:
            base = math.fsum(losses[i][0] for i in group) / n
            cand = math.fsum(losses[i][1] for i in group) / n
            delta = math.fsum(losses[i][1] - losses[i][0] for i in group) / n
            bound = radius(n, policy.alpha, m)
            interval = {"lower": max(-1.0, delta - bound), "upper": min(1.0, delta + bound)}
        if gaps or interval is None:
            status, reason = INCONCLUSIVE, "Insufficient coverage: " + ", ".join(gaps)
        elif interval["lower"] > limits.max_increase:
            status, reason = FAIL, "Lower bound exceeds the allowed increase."
        elif interval["upper"] <= limits.max_increase:
            status, reason = PASS, "Upper bound is within the allowed increase."
        else:
            status, reason = INCONCLUSIVE, "Interval straddles the allowed increase."
        results.append({"name": scope.name, "where": dict(scope.where), "coverage": coverage,
                        "minimums": asdict(limits), "baseline_brier": base, "candidate_brier": cand,
                        "delta_candidate_minus_baseline": delta, "interval": interval,
                        "status": status, "reason": reason})

    sets = [set(g) for g in groups[1:]]
    overlap = []
    for (i, left), (j, right) in combinations(enumerate(sets), 2):
        shared = len(left & right)
        union = len(left) + len(right) - shared
        overlap.append({"left": policy.scopes[i+1].name, "right": policy.scopes[j+1].name,
                        "shared_rows": shared, "jaccard": shared / union if union else None})
    statuses = {r["status"] for r in results}
    status = FAIL if FAIL in statuses else INCONCLUSIVE if INCONCLUSIVE in statuses else PASS
    return {"schema_version": 1, "status": status, "exit_code": STATUS_CODES[status],
            "dataset": {"paired_rows": len(dataset.pairs), "metadata_columns": list(dataset.columns),
                        "baseline_sha256": dataset.baseline_sha256,
                        "candidate_sha256": dataset.candidate_sha256},
            "method": {"metric": "Brier loss change (candidate minus baseline)",
                       "interval": "two-sided Hoeffding with Bonferroni family correction",
                       "family_alpha": policy.alpha, "family_size": m,
                       "per_scope_alpha": policy.alpha / m,
                       "assumptions": ["independent evaluation rows with a representative sampling design",
                                       "scope predicates and thresholds fixed before comparing predictions"]},
            "scopes": results, "slice_overlap": overlap}
