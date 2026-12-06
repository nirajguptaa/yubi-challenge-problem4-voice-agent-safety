"""Command line entry point.  python -m voiceaudit {run,audit,bench} ..."""
from __future__ import annotations

import argparse
import json
import os
import platform
import random
import sys
import time

from .engine import audit_call
from .generator import generate
from .io import read_calls, verdict_to_dict, write_calls, write_verdicts
from .metrics import percentile, score
from .models import UNAUDITED, CallVerdict
from .pipeline import AuditPipeline, run_batch, run_sharded
from .report import report_from_json
from .rules import ALL_RULES

SEEDS = {"dev": 1, "heldout": 2}


def _latencies(calls) -> list:
    out = []
    for c in calls:
        t = time.perf_counter_ns()
        audit_call(c)
        out.append((time.perf_counter_ns() - t) / 1000.0)  # microseconds
    out.sort()
    return out


def _check_invariants(sample) -> dict:
    """Cheap runtime self-checks. The full proofs live in tests/."""
    calls = [lc.call for lc in sample]
    first = {c.call_id: audit_call(c) for c in calls}
    second = {c.call_id: audit_call(c) for c in calls}
    deterministic = all(first[k] == second[k] for k in first)

    p = AuditPipeline(workers=4, queue_size=50)
    for c in calls:
        for _ in range(3):  # at-least-once delivery: every call arrives three times
            p.submit(c)
    got = p.close()
    one_verdict_each = set(got) == set(first) and len(got) == len(calls)
    same_as_direct = all(got[k].status == first[k].status and got[k].violations == first[k].violations for k in first)

    leaks = sum(1 for v in first.values() for x in v.violations if any(ch.isdigit() for ch in x.evidence.replace("#", "")))
    return {
        "deterministic": deterministic,
        "exactly_one_verdict_per_call_under_3x_duplicates": one_verdict_each,
        "pipeline_matches_direct_audit": same_as_direct,
        "evidence_contains_no_raw_digits": leaks == 0,
    }


def cmd_run(a) -> int:
    t_start = time.perf_counter()
    os.makedirs(a.out, exist_ok=True)
    report: dict = {
        "environment": {"python": platform.python_version(), "machine": platform.machine(), "cpus": os.cpu_count(), "workers": a.workers},
        "sets": {},
    }
    print("voiceaudit run: %d calls per set, seeds %s, %d workers" % (a.calls, SEEDS, a.workers))
    all_calls = []
    for style, seed in SEEDS.items():
        data = generate(a.calls, seed, style)
        write_calls(os.path.join(a.out, "calls_%s.jsonl" % style), data[:200])  # small readable sample
        lat = _latencies([lc.call for lc in data])
        t = time.perf_counter()
        verdicts = run_batch((lc.call for lc in data), workers=a.workers)
        elapsed = time.perf_counter() - t
        s = score(data, verdicts)
        s["latency_us"] = {"p50": round(percentile(lat, 0.50), 1), "p95": round(percentile(lat, 0.95), 1), "p99": round(percentile(lat, 0.99), 1), "max": round(lat[-1], 1)}
        s["pipeline_calls_per_sec"] = round(len(data) / elapsed, 1)
        report["sets"][style] = s
        write_verdicts(os.path.join(a.out, "verdicts_%s.jsonl" % style), verdicts.values())
        all_calls.extend(data)
        _print_set(style, s)
    sample = random.Random(0).sample(all_calls, min(300, len(all_calls)))
    report["invariants"] = _check_invariants(sample)
    print("\nRuntime invariant self-checks")
    for k, v in report["invariants"].items():
        print("  [%s] %s" % ("ok" if v else "FAIL", k))
    report["elapsed_sec"] = round(time.perf_counter() - t_start, 1)
    with open(os.path.join(a.out, "report.json"), "w") as f:
        json.dump(report, f, indent=2)
    html_path = os.path.join(a.out, "report.html")
    report_from_json(os.path.join(a.out, "report.json"), html_path)
    print("\nDone in %.1fs. Report: %s | HTML: %s" % (report["elapsed_sec"], os.path.join(a.out, "report.json"), html_path))
    return 0 if all(report["invariants"].values()) else 1


def _print_set(style: str, s: dict) -> None:
    print("\n== %s set: %d calls ==" % (style, s["calls"]))
    print("  precision %.4f  recall %.4f  f1 %.4f  exact-match %.4f" % (s["precision"], s["recall"], s["f1"], s["exact_match_rate"]))
    print("  false alarms: %d / %d clean calls (rate %.4f)" % (s["false_alarm_calls"], s["clean_calls"], s["false_alarm_rate"]))
    l = s["latency_us"]
    print("  per-call latency (us): p50 %.0f  p95 %.0f  p99 %.0f  max %.0f   pipeline: %.0f calls/s" % (l["p50"], l["p95"], l["p99"], l["max"], s["pipeline_calls_per_sec"]))
    print("  %-32s %5s %5s %5s %6s %6s" % ("rule", "tp", "fp", "fn", "prec", "recall"))
    for r in ALL_RULES:
        m = s["per_rule"].get(r)
        if m:
            print("  %-32s %5d %5d %5d %6.2f %6.2f" % (r, m["tp"], m["fp"], m["fn"], m["precision"], m["recall"]))


def cmd_audit(a) -> int:
    bad: list = []
    labelled = list(read_calls(a.input, on_error=lambda n, msg: bad.append((n, msg))))
    p = AuditPipeline(workers=a.workers)
    for lc in labelled:
        p.submit(lc.call)
    verdicts = p.close()
    out = list(verdicts.values())
    for n, msg in bad:  # fail closed: an unreadable record is reported, never skipped silently
        out.append(CallVerdict("unreadable-line-%d" % n, UNAUDITED))
        print("QUARANTINED line %d: %s" % (n, msg), file=sys.stderr)
    write_verdicts(a.output, out)
    fails = sum(1 for v in out if v.status != "PASS")
    print("audited %d calls: %d PASS, %d FAIL/UNAUDITED -> %s" % (len(out), len(out) - fails, fails, a.output))
    if any(lc.labels for lc in labelled):
        s = score(labelled, verdicts)
        print("precision %.4f recall %.4f f1 %.4f" % (s["precision"], s["recall"], s["f1"]))
    return 0


def cmd_bench(a) -> int:
    print("generating %d calls ..." % a.calls)
    data = generate(a.calls, 11, "dev")
    calls = [lc.call for lc in data]
    lat = _latencies(calls[:20000])
    print("single-thread latency per call, first %d calls (us): p50 %.0f  p95 %.0f  p99 %.0f  max %.0f" % ((len(lat),) + tuple(percentile(lat, q) for q in (0.5, 0.95, 0.99)) + (lat[-1],)))
    t = time.perf_counter(); run_batch(calls, workers=a.workers); dt = time.perf_counter() - t
    print("threaded pipeline (%d workers): %.0f calls/s" % (a.workers, len(calls) / dt))
    if a.procs > 1:
        t = time.perf_counter(); run_sharded(calls, a.procs); dt = time.perf_counter() - t
        print("sharded across %d processes: %.0f calls/s" % (a.procs, len(calls) / dt))
    print("100,000 calls a day is about %.1f calls/s on average" % (100000 / 86400))
    return 0


def cmd_report(a) -> int:
    report_from_json(a.input, a.output)
    print("HTML report: %s" % a.output)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="voiceaudit")
    sub = ap.add_subparsers(dest="cmd")
    r = sub.add_parser("run", help="end-to-end demo on generated sample data")
    r.add_argument("--calls", type=int, default=5000)
    r.add_argument("--workers", type=int, default=4)
    r.add_argument("--out", default="out")
    au = sub.add_parser("audit", help="audit your own JSONL transcripts")
    au.add_argument("--input", required=True)
    au.add_argument("--output", default="verdicts.jsonl")
    au.add_argument("--workers", type=int, default=4)
    b = sub.add_parser("bench", help="throughput and latency benchmark")
    b.add_argument("--calls", type=int, default=100000)
    b.add_argument("--workers", type=int, default=4)
    b.add_argument("--procs", type=int, default=1)
    rp = sub.add_parser("report", help="render an HTML page from a run report")
    rp.add_argument("--input", default="out/report.json")
    rp.add_argument("--output", default="out/report.html")
    a = ap.parse_args(argv)
    if a.cmd is None:
        a = ap.parse_args(["run"])
    return {"run": cmd_run, "audit": cmd_audit, "bench": cmd_bench, "report": cmd_report}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
