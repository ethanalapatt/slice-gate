"""CSV reader and auditable prediction pairing."""
from __future__ import annotations

import csv
from dataclasses import dataclass
import hashlib
import io
import math
from pathlib import Path

from .policy import REQUIRED


@dataclass(frozen=True)
class _Prediction:
    y: int
    p: float
    metadata: tuple[str, ...]


@dataclass(frozen=True)
class Pair:
    y: int
    baseline: float
    candidate: float
    metadata: tuple[str, ...]


@dataclass(frozen=True)
class Dataset:
    columns: tuple[str, ...]
    pairs: tuple[Pair, ...]
    baseline_sha256: str
    candidate_sha256: str


def _read(path: Path, source: str) -> tuple[tuple[str, ...], dict[str, _Prediction], str]:
    raw = path.read_bytes()
    with io.StringIO(raw.decode("utf-8-sig"), newline="") as file:
        reader = csv.reader(file, strict=True)
        header = next(reader, [])
        if any(not col.strip() for col in header) or len(set(header)) != len(header):
            raise ValueError(f"{source}: columns must be unique and nonempty")
        missing = REQUIRED - set(header)
        if missing:
            raise ValueError(f"{source}: missing column(s): {', '.join(sorted(missing))}")
        cols = tuple(sorted(set(header) - REQUIRED))
        meta_indices = [header.index(name) for name in cols]
        ident, label, prob = (header.index(name) for name in ("id", "label", "probability"))
        data: dict[str, _Prediction] = {}
        for values in reader:
            row = reader.line_num
            msg = f"{source} line {row}: "
            if len(values) != len(header):
                raise ValueError(msg + "row width does not match header")
            key = values[ident]
            if not key.strip() or key in data:
                raise ValueError(msg + "blank or duplicate id")
            y = values[label]
            if y not in {"0", "1"}:
                raise ValueError(msg + "label must be 0 or 1")
            try:
                p = float(values[prob])
            except ValueError as err:
                raise ValueError(msg + "probability must be numeric") from err
            if not math.isfinite(p) or not 0 <= p <= 1:
                raise ValueError(msg + "probability must be finite and in [0, 1]")
            metadata = tuple(values[i] for i in meta_indices)
            if any(not value.strip() for value in metadata):
                raise ValueError(msg + "metadata values must not be blank")
            data[key] = _Prediction(int(y), p, metadata)
    if not data:
        raise ValueError(f"{source}: no data rows")
    return cols, data, hashlib.sha256(raw).hexdigest()


def pair_files(baseline: Path, candidate: Path) -> Dataset:
    a_cols, a, a_digest = _read(baseline, "baseline")
    b_cols, b, b_digest = _read(candidate, "candidate")
    if a_cols != b_cols:
        raise ValueError("metadata column sets differ between files")
    if a.keys() != b.keys():
        raise ValueError(f"ID sets differ ({len(a.keys() - b.keys())} baseline-only, "
                         f"{len(b.keys() - a.keys())} candidate-only)")
    pairs = []
    for i, key in enumerate(sorted(a), 1):
        a_row, b_row = a[key], b[key]
        if a_row.y != b_row.y or a_row.metadata != b_row.metadata:
            raise ValueError(f"label or metadata differs for paired row {i} in ID order")
        pairs.append(Pair(a_row.y, a_row.p, b_row.p, a_row.metadata))
    return Dataset(a_cols, tuple(pairs), a_digest, b_digest)
