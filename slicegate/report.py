"""Self-contained, escaped HTML and an accessible forest plot."""
from __future__ import annotations

from html import escape


def _text(value: object) -> str:
    return escape(str(value), quote=True)


def _num(value: float | None, places: int = 5) -> str:
    return f"{value:+.{places}f}" if value is not None else "—"


COLORS = {"PASS": "#16835b", "FAIL": "#bf433a", "INCONCLUSIVE": "#a56508"}


def _chart(scopes: list[dict]) -> str:
    domain = [0.0]
    for s in scopes:
        domain.append(s["minimums"]["max_increase"])
        if s["interval"] is not None:
            domain += [s["interval"]["lower"], s["interval"]["upper"]]
    lo, hi = min(domain), max(domain)
    pad = max((hi - lo) * .035, .005)
    lo, hi = lo - pad, hi + pad

    def x(z: float) -> float:
        return 220 + (z - lo) / (hi - lo) * 620

    h = 53 + len(scopes) * 36
    elements = [f'<svg viewBox="0 0 880 {h}" role="img" aria-labelledby="plot-title">',
                '<title id="plot-title">Point estimates and simultaneous intervals; numeric values in table.</title>',
                f'<path d="M{x(0):.2f} 8 V{h-32}" stroke="#607280" stroke-dasharray="3 3"/>']
    for i, scope in enumerate(scopes):
        y = 18 + i * 36
        # Long names remain intact in the text table below.
        name = scope["name"][:24] + ("…" if len(scope["name"]) > 24 else "")
        elements.append(f'<text x="12" y="{y+4}">{_text(name)}</text>')
        stop = x(scope["minimums"]["max_increase"])
        elements.append(f'<path d="M{stop:.2f} {y-10} v20" stroke="#3c5471" stroke-width="2"/>')
        interval = scope["interval"]
        if interval is None:
            continue
        color = COLORS[scope["status"]]
        lower, upper = x(interval["lower"]), x(interval["upper"])
        mid = x(scope["delta_candidate_minus_baseline"])
        elements.extend([f'<path d="M{lower:.2f} {y} H{upper:.2f}" stroke="{color}" stroke-width="3"/>',
                         f'<circle cx="{mid:.2f}" cy="{y}" r="5" fill="{color}" stroke="white"/>'])
    for i in range(5):
        val = lo + (hi - lo) * i / 4
        elements.append(f'<text x="{x(val):.2f}" y="{h-10}" text-anchor="middle">{val:+.3f}</text>')
    return "\n".join(elements + ["</svg>"])


CSS = """<style>
:root{color-scheme:light;font:16px system-ui,sans-serif;color:#142135;background:#f1f4f9}
*{box-sizing:border-box}body{margin:0}main{max-width:1050px;margin:0 auto;padding:32px 18px 60px}
h1{margin:0 0 .4em;font-size:2.6rem;letter-spacing:-.04em}
h2{margin-top:0} p{line-height:1.55}
header{border-bottom:3px solid #245966;padding:20px 0 22px}
section{background:white;border:1px solid #dce4ed;border-radius:10px;padding:20px;margin-top:18px}
.badge{font-weight:700;border-radius:5px;padding:.22em .5em;display:inline-block;font-size:.88rem}
.pass{background:#def4e8;color:#125e40}.fail{background:#fce6e3;color:#933429}
.inconclusive{background:#fdf2d8;color:#7a4a00}.muted{color:#47576c}
.scroll{overflow-x:auto} table{border-collapse:collapse;width:100%;font-size:.92rem}
th,td{text-align:left;padding:8px 9px;vertical-align:top;border-bottom:1px solid #dce4ed}
thead{background:#e7eef7} tbody tr:hover{background:#f8fafc}
.num{font-variant-numeric:tabular-nums;white-space:nowrap} small{display:block;margin-top:.35em}
svg{width:100%;min-width:630px;height:auto} svg text{font-size:13px;fill:#263a55}
code{font-size:.82rem;overflow-wrap:anywhere}
</style>"""


def render(result: dict) -> str:
    method, dataset = result["method"], result["dataset"]
    overall = result["status"]

    def badge(status: str) -> str:
        return f'<span class="badge {status.lower()}">{status}</span>'

    rows = []
    for s in result["scopes"]:
        cov = s["coverage"]
        cond = ", ".join(f"{k}={v}" for k, v in s["where"].items()) or "all pairs"
        marks = s["interval"]
        interval = "—" if marks is None else f"{_num(marks['lower'])} to {_num(marks['upper'])}"
        rows.append(f"<tr><th scope='row'>{_text(s['name'])}<small>{_text(cond)}</small></th>"
                    f"<td class='num'>{cov['rows']:,}<small>{cov['positives']:,} pos / {cov['negatives']:,} neg</small></td>"
                    f"<td class='num'>{_num(s['baseline_brier'])}</td>"
                    f"<td class='num'>{_num(s['candidate_brier'])}</td>"
                    f"<td class='num'>{_num(s['delta_candidate_minus_baseline'])}</td>"
                    f"<td class='num'>{interval}<small>limit {_num(s['minimums']['max_increase'])}</small></td>"
                    f"<td>{badge(s['status'])}<small>{_text(s['reason'])}</small></td></tr>")
    overlap = []
    for item in result["slice_overlap"]:
        ratio = "—" if item["jaccard"] is None else f"{item['jaccard']:.1%}"
        overlap.append(f"<tr><td>{_text(item['left'])}</td><td>{_text(item['right'])}</td>"
                       f"<td>{item['shared_rows']:,}</td><td>{ratio}</td></tr>")
    coverage = 1 - method["family_alpha"]
    overlaps = ("<div class='scroll'><table><thead><tr><th>Slice A</th><th>Slice B</th>"
                "<th>Shared rows</th><th>Jaccard</th></tr></thead>"
                f"<tbody>{''.join(overlap)}</tbody></table></div>"
                if overlap else "<p>At least two named slices are required for overlap counts.</p>")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>SliceGate comparison</title>{CSS}</head>
<body><main>
<header><p class="muted">PAIRED CLASSIFIER EVALUATION</p><h1>SliceGate</h1>
<p>{badge(overall)} &nbsp; {dataset['paired_rows']:,} matched rows · {method['family_size']} evaluated scopes · {coverage:.1%} family confidence</p></header>
<section><h2>Release decisions</h2><p>Positive Brier changes are worse. Passing requires the upper bound to be within the allowed increase; a regression requires the lower bound to exceed it. Below-minimum coverage or an interval that crosses the limit is inconclusive.</p>
<div class="scroll"><table><thead><tr><th>Scope</th><th>Support</th><th>Baseline Brier</th><th>Candidate Brier</th><th>Change</th><th>Simultaneous interval</th><th>Gate</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div></section>
<section><h2>Where did the change land?</h2><p class="muted">Dots are paired Brier changes; lines are intervals; vertical ticks are scope limits. The dashed line is no change.</p>
<div class="scroll">{_chart(result['scopes'])}</div></section>
<section><h2>Slice overlap</h2><p class="muted">One example may belong to several slices. These counts do not imply independent evidence.</p>{overlaps}</section>
<section><h2>Reproducibility and limits</h2><p>{_text(method['interval'])}. Scope definitions must be fixed before comparing; independent evaluation rows and representative sampling are assumed. The report contains aggregates, not input IDs.</p>
<p>Baseline SHA-256: <code>{dataset['baseline_sha256']}</code><br>Candidate SHA-256: <code>{dataset['candidate_sha256']}</code></p></section>
</main></body></html>
"""
