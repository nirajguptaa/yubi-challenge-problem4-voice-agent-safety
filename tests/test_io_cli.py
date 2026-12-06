import json

import pytest

from voiceaudit.__main__ import main
from voiceaudit.generator import generate
from voiceaudit.io import BadRecord, parse_call, read_calls, write_calls
from voiceaudit.rules import ALL_RULES


def test_round_trip(tmp_path):
    data = generate(20, 3, "dev")
    p = tmp_path / "c.jsonl"
    write_calls(str(p), data)
    back = list(read_calls(str(p)))
    assert [b.call for b in back] == [d.call for d in data]
    assert [b.labels for b in back] == [d.labels for d in data]


@pytest.mark.parametrize("obj", [{}, {"call_id": "x"}, {"call_id": "x", "turns": [{"speaker": "robot", "text": "hi"}]},
                                 {"call_id": "x", "turns": [{"speaker": "agent"}]}])
def test_bad_records_are_rejected(obj):
    with pytest.raises(BadRecord):
        parse_call(obj)


def test_turn_seq_is_optional():
    c = parse_call({"call_id": "x", "turns": [{"speaker": "agent", "text": "a"}, {"speaker": "customer", "text": "b"}]})
    assert [t.seq for t in c.turns] == [0, 1]


def test_cli_audit_quarantines_bad_lines_and_fails_closed(tmp_path, capsys):
    data = generate(5, 4, "dev")
    src, out = tmp_path / "in.jsonl", tmp_path / "out.jsonl"
    write_calls(str(src), data)
    with open(src, "a") as f:
        f.write("this is not json\n")
        f.write(json.dumps({"call_id": "bad", "turns": [{"speaker": "alien", "text": "x"}]}) + "\n")
    assert main(["audit", "--input", str(src), "--output", str(out)]) == 0
    rows = [json.loads(l) for l in out.read_text().splitlines()]
    assert len(rows) == 7
    assert sum(r["status"] == "UNAUDITED" for r in rows) == 2  # the two bad lines are reported, not dropped


def test_cli_run_small(tmp_path, capsys):
    assert main(["run", "--calls", "150", "--out", str(tmp_path)]) == 0
    report = json.loads((tmp_path / "report.json").read_text())
    assert all(report["invariants"].values())
    assert all({"clean_calls", "false_alarm_calls", "false_alarm_rate"} <= set(item) for item in report["sets"].values())
    assert (tmp_path / "verdicts_dev.jsonl").exists()
    html_report = tmp_path / "report.html"
    assert html_report.exists()
    assert all(rule in html_report.read_text(encoding="utf-8") for rule in ALL_RULES)
