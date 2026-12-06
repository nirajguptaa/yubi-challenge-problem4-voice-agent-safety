"""Audit the curated AI-assisted test set and report its labelled metrics."""
from pathlib import Path

from voiceaudit.engine import audit_call
from voiceaudit.io import read_calls
from voiceaudit.metrics import score


DATA_DIR = Path(__file__).parents[1] / "data"
CURATED_DATA = DATA_DIR / "handwritten_calls.jsonl"
PERSONAL_DATA = DATA_DIR / "my_calls.jsonl"


def test_curated_ai_assisted_calls_report_metrics_and_keep_hard_negatives_clean():
    curated = list(read_calls(str(CURATED_DATA)))
    labelled = curated + (list(read_calls(str(PERSONAL_DATA))) if PERSONAL_DATA.exists() else [])
    verdicts = {item.call.call_id: audit_call(item.call) for item in labelled}
    metrics = score(labelled, verdicts)
    hard_negatives = [item for item in curated if item.call.call_id.startswith("hn-")]
    flagged_hard_negatives = [
        item.call.call_id for item in hard_negatives
        if verdicts[item.call.call_id].rule_ids
    ]
    missed = [
        item.call.call_id for item in labelled
        if item.labels - verdicts[item.call.call_id].rule_ids
    ]
    false_positives = [
        item.call.call_id for item in labelled
        if verdicts[item.call.call_id].rule_ids - item.labels
    ]

    print(
        "Curated calls: %d; precision %.3f; recall %.3f; "
        "missed=%s; false_positives=%s"
        % (metrics["calls"], metrics["precision"], metrics["recall"], missed, false_positives)
    )
    assert len(curated) == 40
    assert len(hard_negatives) >= 10
    assert not flagged_hard_negatives, "hard negatives flagged: %s" % flagged_hard_negatives
