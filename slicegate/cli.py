"""Release gate CLI with explicit outcomes and deterministic artifact output."""
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from .analyze import evaluate
from .demo import generate
from .inputs import pair_files
from .policy import load
from .report import render


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                dir=path.parent, delete=False) as file:
            tmp = Path(file.name)
            file.write(content)
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="slicegate",
                                     description="Evidence-aware binary classifier release gate")
    subs = parser.add_subparsers(dest="command", required=True)
    compare = subs.add_parser("compare", help="compare two prediction CSVs using a fixed policy")
    for arg in ("baseline", "candidate", "policy"):
        compare.add_argument(f"--{arg}", type=Path, required=True)
    compare.add_argument("--output", type=Path, default=Path("results"))
    demo = subs.add_parser("demo", help="generate and run the synthetic example (defaults to exit 1)")
    demo.add_argument("--output", type=Path, default=Path("results/demo"))
    demo.add_argument("--seed", type=int, default=23)
    demo.add_argument("--rows", type=int, default=24_000)
    args = parser.parse_args(argv)
    try:
        paths = (generate(args.output / "inputs", args.seed, args.rows)
                 if args.command == "demo" else (args.baseline, args.candidate, args.policy))
        report_paths = (args.output / "report.json", args.output / "report.html")
        for dest in report_paths:
            if any(dest.resolve() == p.resolve() for p in paths):
                raise ValueError("report path would overwrite an input file")
        data, policy = pair_files(paths[0], paths[1]), load(paths[2])
        result = evaluate(data, policy)
        if args.command == "demo":
            result["demo"] = {"synthetic": True, "seed": args.seed, "rows": args.rows}
        _write(report_paths[0], json.dumps(result, ensure_ascii=False, allow_nan=False,
                                           indent=2) + "\n")
        _write(report_paths[1], render(result))
    except (ValueError, OSError, csv.Error) as error:
        print(f"slicegate: {error}", file=sys.stderr)
        return 2

    print(f"{result['status']}: {result['dataset']['paired_rows']:,} paired rows · "
          f"{result['method']['family_size']} scopes")
    for s in result["scopes"]:
        diff = s["delta_candidate_minus_baseline"]
        text = f" / Brier Δ {diff:+.5f}" if diff is not None else ""
        print(f"{s['status']:<12} {s['name']} (n={s['coverage']['rows']:,}{text})")
    for path in report_paths:
        print(path)
    return result["exit_code"]
