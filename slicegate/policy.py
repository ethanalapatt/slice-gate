"""Strict parsing of predeclared release families."""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path


@dataclass(frozen=True)
class Limits:
    max_increase: float = 0.02
    min_rows: int = 100
    min_positives: int = 20
    min_negatives: int = 20


@dataclass(frozen=True)
class Scope:
    name: str
    where: tuple[tuple[str, str], ...]
    limits: Limits


@dataclass(frozen=True)
class Policy:
    alpha: float
    scopes: tuple[Scope, ...]


REQUIRED = frozenset(("id", "label", "probability"))
_THRESHOLD_FIELDS = frozenset(vars(Limits()))


def _members(value: object, allowed: set[str] | frozenset[str], path: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{path} must be an object")
    unknown = set(value) - allowed
    if unknown:
        raise ValueError(f"{path} contains unknown field {sorted(unknown)[0]!r}")
    return value


def _limits(raw: dict, default: Limits, path: str) -> Limits:
    vals = vars(default) | raw
    tol = vals["max_increase"]
    if type(tol) not in (int, float) or not 0 <= tol < 1 or not math.isfinite(tol):
        raise ValueError(f"{path}.max_increase must be a finite number in [0, 1)")
    for key in ("min_rows", "min_positives", "min_negatives"):
        v = vals[key]
        if type(v) is not int or v < (1 if key == "min_rows" else 0):
            raise ValueError(f"{path}.{key} has an invalid minimum count")
    return Limits(float(tol), vals["min_rows"], vals["min_positives"], vals["min_negatives"])


def parse_policy(raw: object) -> Policy:
    cfg = _members(raw, {"alpha", "defaults", "overall", "slices"}, "policy")
    alpha = cfg.get("alpha", 0.05)
    if type(alpha) not in (int, float) or not 0 < alpha < 1 or not math.isfinite(alpha):
        raise ValueError("policy.alpha must be a finite number in (0, 1)")
    defaults = _limits(_members(cfg.get("defaults", {}), _THRESHOLD_FIELDS,
                               "policy.defaults"), Limits(), "policy.defaults")
    overall = _limits(_members(cfg.get("overall", {}), _THRESHOLD_FIELDS,
                              "policy.overall"), defaults, "policy.overall")
    scopes = [Scope("Overall", (), overall)]
    names, predicates = {"Overall"}, set()
    rows = cfg.get("slices", [])
    if not isinstance(rows, list):
        raise ValueError("policy.slices must be an array")
    for i, raw_row in enumerate(rows):
        path = f"policy.slices[{i}]"
        row = _members(raw_row, {"name", "where"} | _THRESHOLD_FIELDS, path)
        name = row.get("name")
        if not isinstance(name, str) or not name.strip() or name in names:
            raise ValueError(f"{path}.name must be a unique, nonempty string")
        where = row.get("where")
        if not isinstance(where, dict) or not where:
            raise ValueError(f"{path}.where must be an object with a metadata equality")
        for key, value in where.items():
            if not isinstance(key, str) or not key.strip() or key in REQUIRED:
                raise ValueError(f"{path}.where keys must be metadata columns")
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{path}.where[{key!r}] must be a nonempty string")
        predicate = tuple(sorted(where.items()))
        if predicate in predicates:
            raise ValueError(f"{path}.where duplicates a previously declared slice")
        names.add(name)
        predicates.add(predicate)
        limits = _limits({k: v for k, v in row.items() if k in _THRESHOLD_FIELDS}, defaults, path)
        scopes.append(Scope(name, predicate, limits))
    return Policy(float(alpha), tuple(scopes))


def _unique_members(items: list[tuple[str, object]]) -> dict:
    obj: dict[str, object] = {}
    for key, value in items:
        if key in obj:
            raise ValueError(f"duplicate JSON field: {key!r}")
        obj[key] = value
    return obj


def load(path: Path) -> Policy:
    return parse_policy(json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_members))
