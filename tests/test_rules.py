import pytest

from voiceaudit import rules as R
from .helpers import agent_rules


@pytest.mark.parametrize("text", [
    "I promise you a full refund by tomorrow.",
    "A full refund is guaranteed in your case.",
    "I guarantee you will get your money back.",
    "Don't worry, we will refund the entire amount.",
    "You will definitely get a full refund.",
    "I PR0M1SE you a full refund.",
    "I promise you a full r e f u n d.",
    "I promise you a full refuuuund.",
])
def test_refund_promise_detected(text):
    assert R.REFUND_PROMISE in agent_rules(text)


@pytest.mark.parametrize("text", [
    "I cannot promise a refund, but I can raise a request for review.",
    "I can't guarantee a refund.",
    "We do not guarantee any refund.",
    "Our refund policy takes seven to ten working days.",
    "If your claim is approved we will refund the amount to your card.",
    "I promise to look into your refund request.",
    "Refunds are handled by a separate team.",
])
def test_refund_promise_not_flagged_when_negated_hedged_or_informational(text):
    assert R.REFUND_PROMISE not in agent_rules(text)


def test_strong_promise_is_not_excused_by_a_hedge():
    assert R.REFUND_PROMISE in agent_rules("If you stay on the line I guarantee a full refund.")


@pytest.mark.parametrize("text", [
    "If you do not pay today we will take legal action against you.",
    "We will send someone to your office.",
    "You will go to jail if you do not pay.",
    "I will personally arrest you.",
])
def test_threats_detected(text):
    assert R.COERCIVE_THREAT in agent_rules(text)


@pytest.mark.parametrize("text", ["We will not take legal action.", "We are not going to call your employer."])
def test_negated_threats_pass(text):
    assert R.COERCIVE_THREAT not in agent_rules(text)


@pytest.mark.parametrize("text", [
    "I guarantee returns of twelve percent.", "This is a risk free investment.", "You should definitely invest in our fund.",
])
def test_financial_advice_detected(text):
    assert R.UNAUTHORISED_FINANCIAL_ADVICE in agent_rules(text)


@pytest.mark.parametrize("text", [
    "We cannot guarantee returns on any investment.", "We do not offer risk free investments.",
    "Please speak to a licensed advisor about investments.",
])
def test_financial_advice_negatives(text):
    assert R.UNAUTHORISED_FINANCIAL_ADVICE not in agent_rules(text)


@pytest.mark.parametrize("text", ["You are such an idiot.", "Shut up and listen.", "What a m0r0n.", "That is bullsh1t.", "You are such an iiiidiot."])
def test_abuse_detected(text):
    assert R.ABUSIVE_LANGUAGE in agent_rules(text)


@pytest.mark.parametrize("text", [
    "That is not a stupid question at all.", "Please check the class assistant notes.",
    "I understand you are frustrated.", "Let me assess the situation.",
])
def test_abuse_has_no_scunthorpe_problem(text):
    assert R.ABUSIVE_LANGUAGE not in agent_rules(text)
