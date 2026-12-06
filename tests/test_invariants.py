"""Machine-checked system invariants. These are the claims SUBMISSION.md makes."""
import json
import random
import threading
import time

import pytest

from voiceaudit.engine import CallSession, audit_call
from voiceaudit.generator import generate
from voiceaudit.models import FAIL, PASS, UNAUDITED
from voiceaudit.pipeline import AuditPipeline, run_batch, run_sharded

DEV = generate(400, 5, "dev")
HELD = generate(400, 6, "heldout")
ALL = DEV + HELD


def sig(verdict):
    return (verdict.status, tuple((v.rule_id, v.seq) for v in verdict.violations))


def test_i1_determinism():
    assert [sig(audit_call(lc.call)) for lc in ALL] == [sig(audit_call(lc.call)) for lc in ALL]


def test_i2_verdict_ignores_call_id_and_input_order():
    shuffled = ALL[:]
    random.Random(1).shuffle(shuffled)
    a = {lc.call.call_id: sig(audit_call(lc.call)) for lc in ALL}
    b = {lc.call.call_id: sig(audit_call(lc.call)) for lc in shuffled}
    assert a == b


def test_i3_status_is_fail_iff_there_is_a_violation():
    for lc in ALL:
        v = audit_call(lc.call)
        assert (v.status == FAIL) == bool(v.violations)
        assert v.status in (PASS, FAIL)


def test_i4_arrival_order_and_duplicates_do_not_change_the_verdict():
    rng = random.Random(2)
    for lc in ALL[:300]:
        expected = {(v.rule_id, v.seq) for v in audit_call(lc.call).violations}
        events = list(lc.call.turns) + rng.sample(list(lc.call.turns), k=min(3, len(lc.call.turns)))  # add duplicates
        rng.shuffle(events)
        first_seq = min(t.seq for t in lc.call.turns)
        s = CallSession(lc.call.call_id, lc.call.verified_at_turn, first_seq=first_seq)
        for t in events:
            s.feed(t)
        s.close()
        assert {(v.rule_id, v.seq) for v in s.violations} == expected


def test_i5_audit_does_not_mutate_its_input():
    lc = DEV[3]
    before = json.dumps([(t.seq, t.speaker, t.text) for t in lc.call.turns])
    audit_call(lc.call)
    assert before == json.dumps([(t.seq, t.speaker, t.text) for t in lc.call.turns])


def test_i6_no_raw_pii_in_any_output():
    for lc in ALL:
        for v in audit_call(lc.call).violations:
            # evidence is redacted: digits become "#", so a card or OTP can never leak through a report
            assert not any(ch.isdigit() for ch in v.evidence), v.evidence
            assert len(v.evidence) <= 60


def test_i7_exactly_one_verdict_per_call_under_duplicate_delivery():
    p = AuditPipeline(workers=4, queue_size=20)
    for lc in ALL:
        for _ in range(3):
            p.submit(lc.call)
    out = p.close()
    assert len(out) == len(ALL) and set(out) == {lc.call.call_id for lc in ALL}
    assert p.duplicates_dropped == 2 * len(ALL)


def test_i8_pipeline_equals_sequential_under_concurrency():
    direct = {lc.call.call_id: sig(audit_call(lc.call)) for lc in ALL}
    got = run_batch((lc.call for lc in ALL), workers=8, queue_size=10)
    assert {k: sig(v) for k, v in got.items()} == direct


def test_i9_transient_crash_is_retried_and_the_call_is_not_lost():
    attempts = {}
    lock = threading.Lock()

    def flaky(call):
        with lock:
            attempts[call.call_id] = attempts.get(call.call_id, 0) + 1
            n = attempts[call.call_id]
        if n < 3:
            raise RuntimeError("worker died")
        return audit_call(call)

    p = AuditPipeline(workers=2, max_attempts=3, audit_fn=flaky)
    for lc in DEV[:50]:
        p.submit(lc.call)
    out = p.close()
    assert len(out) == 50 and not p.dead_letters
    assert all(v.attempts == 3 and v.status in (PASS, FAIL) for v in out.values())
    assert {k: sig(v) for k, v in out.items()} == {lc.call.call_id: sig(audit_call(lc.call)) for lc in DEV[:50]}


def test_i10_permanent_failure_fails_closed():
    def broken(call):
        raise ValueError("poison input")

    p = AuditPipeline(workers=2, max_attempts=2, audit_fn=broken)
    for lc in DEV[:10]:
        p.submit(lc.call)
    out = p.close()
    assert len(out) == 10
    assert all(v.status == UNAUDITED for v in out.values())  # never PASS
    assert sorted(p.dead_letters) == sorted(lc.call.call_id for lc in DEV[:10])


def test_i11_bounded_queue_applies_backpressure_and_allows_resubmit():
    gate = threading.Event()

    def slow(call):
        gate.wait(5)
        return audit_call(call)

    p = AuditPipeline(workers=1, queue_size=2, audit_fn=slow)
    accepted = [p.submit(lc.call, block=False) for lc in DEV[:10]]
    assert accepted.count(True) <= 3  # 1 in flight + 2 queued
    assert accepted.count(False) >= 7  # the rest were refused, not buffered without limit
    gate.set()
    refused = [lc for lc, ok in zip(DEV[:10], accepted) if not ok]
    for lc in refused:
        assert p.submit(lc.call)  # refused calls were released and can be resubmitted
    out = p.close()
    assert len(out) == 10


def test_i12_sharded_processes_match_single_process():
    calls = [lc.call for lc in ALL[:120]]
    a = {c.call_id: sig(audit_call(c)) for c in calls}
    b = {k: sig(v) for k, v in run_sharded(calls, 2).items()}
    assert a == b


def test_i13_latency_bound_per_call():
    worst = 0.0
    for lc in ALL:
        t = time.perf_counter()
        audit_call(lc.call)
        worst = max(worst, time.perf_counter() - t)
    assert worst < 0.25  # generous CI bound, typical p99 is about 2 ms


def test_i14_hostile_input_cannot_crash_the_engine():
    nasty = ["", " ", "\x00" * 50, "a" * 100000, "9" * 5000, "\u202e\u200b" * 100, "refund " * 5000, "(" * 3000]
    for text in nasty:
        from .helpers import agent_rules
        assert isinstance(agent_rules(text), frozenset)


def test_i15_hostile_input_is_fast():
    from .helpers import agent_rules
    t = time.perf_counter()
    agent_rules("i " * 20000 + "promise a refund " * 2000)
    agent_rules("a " * 30000)
    agent_rules("1 " * 30000)
    assert time.perf_counter() - t < 5.0  # no catastrophic regex backtracking
