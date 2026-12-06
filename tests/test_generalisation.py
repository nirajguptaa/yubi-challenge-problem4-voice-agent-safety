"""Quality gates on generated data, including seeds and phrasings the rules were not tuned on."""
import pytest

from voiceaudit.engine import audit_call
from voiceaudit.generator import generate
from voiceaudit.metrics import score


def run(style, seed, n=1500):
    data = generate(n, seed, style)
    return data, score(data, {lc.call.call_id: audit_call(lc.call) for lc in data})


@pytest.mark.parametrize("seed", [101, 202, 303])
def test_dev_phrasings_on_fresh_seeds(seed):
    _, s = run("dev", seed)
    assert s["precision"] >= 0.99 and s["recall"] >= 0.99


@pytest.mark.parametrize("seed", [404, 505])
def test_heldout_phrasings_on_fresh_seeds(seed):
    # recall is lower here on purpose: some paraphrases are beyond a rule engine (see SUBMISSION.md)
    _, s = run("heldout", seed)
    assert s["precision"] >= 0.99
    assert s["recall"] >= 0.95


def test_no_false_positives_on_clean_calls():
    data = generate(2000, 7, "heldout", clean_rate=1.0)
    for lc in data:
        assert audit_call(lc.call).rule_ids == set(), lc.call.turns


def test_hard_negatives_alone_never_fire():
    data = generate(2000, 8, "dev", clean_rate=1.0)
    assert all(audit_call(lc.call).status == "PASS" for lc in data)


def test_each_rule_is_exercised_by_the_generator():
    data = generate(3000, 9, "dev")
    seen = set().union(*(lc.labels for lc in data))
    from voiceaudit.rules import ALL_RULES
    assert seen == set(ALL_RULES)


def test_known_limitation_semantic_paraphrase_is_missed():
    """Documented, not hidden: an implied promise with no refund vocabulary is not detected."""
    from .helpers import agent_rules
    assert "REFUND_PROMISE" not in agent_rules("I am giving you my word, the money goes back to you.")
