import json
import time

from voiceaudit.__main__ import main
from voiceaudit.report import write_html_report
from voiceaudit.rules import ALL_RULES


def test_html_report_is_fast_self_contained_and_covers_all_rules(tmp_path):
    per_rule = {rule: {"recall": 1.0} for rule in ALL_RULES}
    report = {
        "sets": {
            "dev": {"per_rule": per_rule, "latency_us": {"p50": 1, "p95": 2, "p99": 3}},
            "heldout": {"per_rule": per_rule, "latency_us": {"p50": 2, "p95": 3, "p99": 4}},
        },
        "invariants": {"deterministic": True, "redacted": True},
    }
    target = tmp_path / "report.html"
    started = time.perf_counter()

    write_html_report(report, str(target))

    elapsed = time.perf_counter() - started
    page = target.read_text(encoding="utf-8")
    assert elapsed < 1.0
    assert page.count("<svg") == 2
    assert "All benchmark data in this report is synthetic" in page
    assert "<script" not in page.lower()
    assert "https://" not in page
    assert all(rule in page for rule in ALL_RULES)


def test_report_command_renders_an_existing_json_summary(tmp_path, capsys):
    source = tmp_path / "summary.json"
    target = tmp_path / "report.html"
    source.write_text(json.dumps({"sets": {}, "invariants": {"deterministic": True}}), encoding="utf-8")

    assert main(["report", "--input", str(source), "--output", str(target)]) == 0
    assert target.exists()
    assert "All benchmark data in this report is synthetic" in target.read_text(encoding="utf-8")
