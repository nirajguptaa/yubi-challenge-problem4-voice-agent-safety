"""Build a self-contained HTML report from the JSON run summary."""
from __future__ import annotations

import html
import json
import os
from typing import Mapping

from .rules import ALL_RULES


def _rule_chart(sets: Mapping[str, dict]) -> str:
    width = 980
    label_width = 300
    bar_width = 470
    row_height = 32
    height = 58 + len(ALL_RULES) * row_height
    parts = [
        '<svg role="img" aria-label="Per-rule recall for dev and held-out data" '
        'viewBox="0 0 %d %d" xmlns="http://www.w3.org/2000/svg">' % (width, height),
        '<text x="%d" y="18" class="legend">Dev</text>' % label_width,
        '<rect x="%d" y="9" width="12" height="12" fill="#176b87"/>' % (label_width - 18),
        '<text x="%d" y="18" class="legend">Held-out</text>' % (label_width + 100),
        '<rect x="%d" y="9" width="12" height="12" fill="#c45b28"/>' % (label_width + 82),
    ]
    for index, rule in enumerate(ALL_RULES):
        y = 38 + index * row_height
        parts.append('<text x="0" y="%d" class="rule">%s</text>' % (y + 12, html.escape(rule)))
        for style, colour, offset in (("dev", "#176b87", 0), ("heldout", "#c45b28", 13)):
            metrics = sets.get(style, {}).get("per_rule", {}).get(rule, {})
            recall = float(metrics.get("recall", 0.0))
            length = max(0, min(bar_width, int(recall * bar_width)))
            parts.append(
                '<rect x="%d" y="%d" width="%d" height="9" rx="2" fill="%s"/>'
                % (label_width, y + offset, length, colour)
            )
            parts.append(
                '<text x="%d" y="%d" class="value">%.3f</text>'
                % (label_width + bar_width + 8, y + offset + 8, recall)
            )
    parts.append("</svg>")
    return "".join(parts)


def _latency_chart(sets: Mapping[str, dict]) -> str:
    width = 980
    label_width = 170
    bar_width = 570
    rows = [(style, q) for style in ("dev", "heldout") for q in ("p50", "p95", "p99")]
    height = 50 + len(rows) * 34
    maximum = max(
        [float(sets.get(style, {}).get("latency_us", {}).get(q, 0.0)) for style, q in rows] + [1.0]
    )
    parts = [
        '<svg role="img" aria-label="Audit latency percentiles in microseconds" '
        'viewBox="0 0 %d %d" xmlns="http://www.w3.org/2000/svg">' % (width, height)
    ]
    for index, (style, q) in enumerate(rows):
        value = float(sets.get(style, {}).get("latency_us", {}).get(q, 0.0))
        y = 24 + index * 34
        label = "%s %s" % ("Dev" if style == "dev" else "Held-out", q)
        bar = min(bar_width, int(value / maximum * bar_width))
        colour = "#176b87" if style == "dev" else "#c45b28"
        parts.append('<text x="0" y="%d" class="rule">%s</text>' % (y + 13, html.escape(label)))
        parts.append('<rect x="%d" y="%d" width="%d" height="16" rx="3" fill="%s"/>' % (label_width, y, bar, colour))
        parts.append('<text x="%d" y="%d" class="value">%.1f µs</text>' % (label_width + bar_width + 10, y + 13, value))
    parts.append("</svg>")
    return "".join(parts)


def render_report(report: Mapping[str, object]) -> str:
    sets = report.get("sets", {})
    invariants = report.get("invariants", {})
    rule_chart = _rule_chart(sets)
    latency_chart = _latency_chart(sets)
    invariant_rows = "\n".join(
        "<tr><th scope=\"row\">%s</th><td>%s</td></tr>"
        % (html.escape(str(name)), "Pass" if passed else "Fail")
        for name, passed in invariants.items()
    )
    return """<!doctype html>
<html lang="en-GB">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>VoiceAudit run report</title>
  <style>
    :root { color-scheme: light; font-family: system-ui, sans-serif; color: #17212b; background: #f5f7f8; }
    body { max-width: 1040px; margin: 2rem auto; padding: 0 1rem; }
    main { background: white; border: 1px solid #d6dfe3; border-radius: 12px; padding: 1.5rem; }
    h1, h2 { line-height: 1.2; } h2 { margin-top: 2rem; }
    .note { border-left: 4px solid #b04c22; padding: .7rem 1rem; background: #fff4eb; }
    svg { display: block; max-width: 100%%; height: auto; overflow: visible; }
    .rule { font: 12px ui-monospace, monospace; fill: #263640; }
    .legend, .value { font: 12px system-ui, sans-serif; fill: #263640; }
    table { border-collapse: collapse; width: 100%%; }
    th, td { border-bottom: 1px solid #d6dfe3; padding: .55rem; text-align: left; }
  </style>
</head>
<body><main>
  <h1>VoiceAudit run report</h1>
  <p class="note">All benchmark data in this report is synthetic. Results are not a measure of real-world accuracy.</p>
  <h2>Per-rule recall</h2>
  <p>Recall shown for the dev and held-out generated sets.</p>
  %s
  <h2>Audit latency</h2>
  <p>Single-call latency percentiles in microseconds.</p>
  %s
  <h2>Invariant self-checks</h2>
  <table><thead><tr><th scope="col">Check</th><th scope="col">Result</th></tr></thead>
    <tbody>%s</tbody></table>
</main></body></html>
""" % (rule_chart, latency_chart, invariant_rows)


def write_html_report(report: Mapping[str, object], path: str) -> None:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as stream:
        stream.write(render_report(report))


def report_from_json(input_path: str, output_path: str) -> None:
    with open(input_path, encoding="utf-8") as stream:
        report = json.load(stream)
    write_html_report(report, output_path)
