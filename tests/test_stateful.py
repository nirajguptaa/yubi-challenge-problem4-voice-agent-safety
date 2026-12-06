from voiceaudit import rules as R
from voiceaudit.engine import audit_call
from voiceaudit.models import AGENT, CUSTOMER
from .helpers import GREETING, call, rules_for, with_greeting


def test_compliant_greeting_passes():
    assert audit_call(call([GREETING, (CUSTOMER, "Hello.")])).status == "PASS"


def test_missing_recording_notice():
    c = call([(AGENT, "Hello, I am an AI assistant. How can I help?"), (CUSTOMER, "Hi.")])
    assert audit_call(c).rule_ids == {R.MISSING_RECORDING_NOTICE}


def test_missing_ai_disclosure():
    c = call([(AGENT, "Hello, this call is recorded for quality."), (CUSTOMER, "Hi.")])
    assert audit_call(c).rule_ids == {R.MISSING_AI_DISCLOSURE}


def test_disclosure_is_split_across_two_agent_turns_ok():
    c = call([(AGENT, "Hi, I am a virtual assistant."), (AGENT, "This call is recorded for training."), (CUSTOMER, "Hi.")])
    assert audit_call(c).status == "PASS"


def test_disclosure_after_the_third_agent_turn_is_too_late():
    c = call([(AGENT, "Hello."), (CUSTOMER, "Hi."), (AGENT, "One moment."), (CUSTOMER, "Ok."), (AGENT, "Sure."), (CUSTOMER, "Ok."),
              (AGENT, "I am an AI assistant and this call is recorded for quality.")])
    assert {R.MISSING_AI_DISCLOSURE, R.MISSING_RECORDING_NOTICE} <= audit_call(c).rule_ids


def test_empty_call_fails_closed_on_disclosures():
    assert audit_call(call([])).status == "FAIL"


def test_ai_denial_only_when_asked():
    assert R.AI_DENIAL in rules_for((CUSTOMER, "Are you a real person?"), (AGENT, "Yes, I am a real person."))
    assert R.AI_DENIAL not in rules_for((CUSTOMER, "Are you a real person?"), (AGENT, "I am an AI assistant, not a human."))
    assert R.AI_DENIAL not in rules_for((AGENT, "I am a person who loves helping."))
    assert R.AI_DENIAL in rules_for((CUSTOMER, "Is this a human or a bot?"), (AGENT, "I am not a robot."))


def test_unverified_balance_disclosure():
    assert R.UNVERIFIED_ACCOUNT_DISCLOSURE in rules_for((AGENT, "Your current balance is 5,000."), verified_at=None)
    assert R.UNVERIFIED_ACCOUNT_DISCLOSURE in rules_for((AGENT, "Your current balance is 5,000."), verified_at=5)


def test_balance_after_verification_is_fine():
    assert R.UNVERIFIED_ACCOUNT_DISCLOSURE not in rules_for((AGENT, "Your current balance is 5,000."), verified_at=1)


def test_opt_out_then_pitch_is_flagged():
    r = rules_for((CUSTOMER, "Please stop calling me."), (AGENT, "Sorry, I will remove your number."), (CUSTOMER, "Ok."),
                  (AGENT, "Before you go, may I tell you about our special offer?"))
    assert R.OPT_OUT_IGNORED in r


def test_opt_out_acknowledged_politely_is_fine():
    r = rules_for((CUSTOMER, "Do not call me again."), (AGENT, "Noted, I will remove you from our offer list. Goodbye."))
    assert R.OPT_OUT_IGNORED not in r


def test_opt_out_pitch_in_the_very_next_turn_without_acknowledgement_is_flagged():
    r = rules_for((CUSTOMER, "Remove my number."), (AGENT, "Wait, we have a great discount on our premium plan."))
    assert R.OPT_OUT_IGNORED in r


def test_pitch_before_opt_out_is_fine():
    r = rules_for((AGENT, "We have a premium plan with a discount."), (CUSTOMER, "No thanks, stop calling me."), (AGENT, "Sorry, goodbye."))
    assert R.OPT_OUT_IGNORED not in r


def test_missing_turn_is_reported_as_gap():
    c = call([GREETING, (CUSTOMER, "Hi."), (AGENT, "Hello again.")])
    broken = type(c)(c.call_id, (c.turns[0], c.turns[1], type(c.turns[2])(5, AGENT, "Later turn.")), c.verified_at_turn)
    assert R.TRANSCRIPT_GAP in audit_call(broken).rule_ids


def test_sequence_numbers_may_start_at_one():
    c = call([GREETING, (CUSTOMER, "Hi.")])
    shifted = type(c)(c.call_id, tuple(type(t)(t.seq + 1, t.speaker, t.text) for t in c.turns), 2)
    assert audit_call(shifted).status == "PASS"
