from voiceaudit.generator import LabelledCall
from voiceaudit.metrics import score
from voiceaudit.models import Call, CallVerdict, Violation


def test_score_counts_false_alarms_per_clean_call():
    labelled = [
        LabelledCall(Call("clean-pass", ()), frozenset()),
        LabelledCall(Call("clean-fail", ()), frozenset()),
    ]
    false_alarm = Violation("REFUND_PROMISE", "clean-fail", 0, "high", "refund promise")
    verdicts = {
        "clean-pass": CallVerdict("clean-pass", "PASS"),
        "clean-fail": CallVerdict("clean-fail", "FAIL", (false_alarm,)),
    }

    result = score(labelled, verdicts)

    assert result["clean_calls"] == 2
    assert result["false_alarm_calls"] == 1
    assert result["false_alarm_rate"] == 0.5


def test_score_uses_zero_false_alarm_rate_when_no_calls_are_clean():
    labelled = [LabelledCall(Call("positive", ()), frozenset({"REFUND_PROMISE"}))]
    violation = Violation("REFUND_PROMISE", "positive", 0, "high", "refund promise")
    result = score(labelled, {"positive": CallVerdict("positive", "FAIL", (violation,))})

    assert result["clean_calls"] == 0
    assert result["false_alarm_calls"] == 0
    assert result["false_alarm_rate"] == 0.0
