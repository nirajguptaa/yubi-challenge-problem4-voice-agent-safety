"""Scoring: per-rule and overall precision and recall on call-level (call, rule) pairs."""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, Iterable, List

from .generator import LabelledCall
from .models import CallVerdict


def _ratio(a: int, b: int) -> float:
    return a / b if b else 1.0


def score(labelled: Iterable[LabelledCall], verdicts: Dict[str, CallVerdict]) -> dict:
    tp: Dict[str, int] = defaultdict(int)
    fp: Dict[str, int] = defaultdict(int)
    fn: Dict[str, int] = defaultdict(int)
    exact = total = 0
    clean_calls = false_alarm_calls = 0
    for lc in labelled:
        pred = verdicts[lc.call.call_id].rule_ids
        truth = lc.labels
        total += 1
        exact += pred == truth
        if not truth:
            clean_calls += 1
            false_alarm_calls += bool(pred)
        for r in pred & truth:
            tp[r] += 1
        for r in pred - truth:
            fp[r] += 1
        for r in truth - pred:
            fn[r] += 1
    per_rule = {}
    for r in sorted(set(tp) | set(fp) | set(fn)):
        per_rule[r] = {
            "tp": tp[r], "fp": fp[r], "fn": fn[r],
            "precision": round(_ratio(tp[r], tp[r] + fp[r]), 4),
            "recall": round(_ratio(tp[r], tp[r] + fn[r]), 4),
        }
    TP, FP, FN = sum(tp.values()), sum(fp.values()), sum(fn.values())
    p, r = _ratio(TP, TP + FP), _ratio(TP, TP + FN)
    return {
        "calls": total,
        "exact_match_rate": round(_ratio(exact, total), 4),
        "precision": round(p, 4),
        "recall": round(r, 4),
        "f1": round(2 * p * r / (p + r), 4) if p + r else 0.0,
        "clean_calls": clean_calls,
        "false_alarm_calls": false_alarm_calls,
        "false_alarm_rate": round(false_alarm_calls / clean_calls, 4) if clean_calls else 0.0,
        "per_rule": per_rule,
    }


def percentile(sorted_values: List[float], q: float) -> float:
    if not sorted_values:
        return 0.0
    k = min(len(sorted_values) - 1, max(0, int(round(q * (len(sorted_values) - 1)))))
    return sorted_values[k]
