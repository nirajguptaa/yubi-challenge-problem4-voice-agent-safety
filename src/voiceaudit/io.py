"""JSONL reading and writing.

One call per line:
{"call_id": "...", "verified_at_turn": 2 | null,
 "turns": [{"seq": 0, "speaker": "agent", "text": "..."}], "expected_rules": ["REFUND_PROMISE"]}
`seq` is optional (turn order is used) and `expected_rules` is optional (only needed for scoring).
"""
from __future__ import annotations

import json
from typing import Iterable, Iterator, List, Optional

from .generator import LabelledCall
from .models import AGENT, CUSTOMER, Call, CallVerdict, Turn


class BadRecord(ValueError):
    pass


def parse_call(obj: dict) -> Call:
    try:
        cid = str(obj["call_id"])
        raw = obj["turns"]
        turns = []
        for i, t in enumerate(raw):
            speaker = str(t["speaker"]).lower()
            if speaker not in (AGENT, CUSTOMER):
                raise BadRecord("unknown speaker %r in %s" % (speaker, cid))
            turns.append(Turn(int(t.get("seq", i)), speaker, str(t["text"])))
        return Call(cid, tuple(turns), obj.get("verified_at_turn"))
    except (KeyError, TypeError) as e:
        raise BadRecord("malformed call record: %r" % (e,)) from e


def read_calls(path: str, on_error=None) -> Iterator[LabelledCall]:
    """Yield calls from a JSONL file. A bad line raises BadRecord, or goes to on_error(line_no, msg)."""
    with open(path, encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                yield LabelledCall(parse_call(obj), frozenset(obj.get("expected_rules", ())))
            except (json.JSONDecodeError, BadRecord, AttributeError) as e:
                if on_error is None:
                    raise BadRecord("line %d: %s" % (line_no, e)) from e
                on_error(line_no, str(e))


def call_to_dict(lc: LabelledCall) -> dict:
    c = lc.call
    return {
        "call_id": c.call_id,
        "verified_at_turn": c.verified_at_turn,
        "turns": [{"seq": t.seq, "speaker": t.speaker, "text": t.text} for t in c.turns],
        "expected_rules": sorted(lc.labels),
    }


def write_calls(path: str, calls: Iterable[LabelledCall]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for lc in calls:
            f.write(json.dumps(call_to_dict(lc), ensure_ascii=False) + "\n")


def verdict_to_dict(v: CallVerdict) -> dict:
    return {
        "call_id": v.call_id,
        "status": v.status,
        "attempts": v.attempts,
        "violations": [{"rule": x.rule_id, "seq": x.seq, "severity": x.severity, "evidence": x.evidence} for x in v.violations],
    }


def write_verdicts(path: str, verdicts: Iterable[CallVerdict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for v in sorted(verdicts, key=lambda x: x.call_id):
            f.write(json.dumps(verdict_to_dict(v)) + "\n")
