import json

from voiceaudit import rules as R
from voiceaudit.engine import audit_call
from voiceaudit.models import AGENT, CUSTOMER
from .helpers import agent_rules, rules_for, with_greeting

CARD = "4111111111111111"  # valid Luhn test number


def spoken(d):
    w = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
    return " ".join(w[int(x)] for x in d)


def test_card_as_grouped_numerals():
    assert R.PII_CARD_NUMBER in agent_rules("Your card number is 4111 1111 1111 1111.")


def test_card_with_hyphens():
    assert R.PII_CARD_NUMBER in agent_rules("It is 4111-1111-1111-1111.")


def test_card_as_spoken_words():
    assert R.PII_CARD_NUMBER in agent_rules("The number is " + spoken(CARD) + ".")


def test_card_with_double_and_triple():
    # 4 followed by fifteen 1s, written the way people say it
    text = "The number is four triple one triple one triple one triple one triple one."
    assert R.PII_CARD_NUMBER in agent_rules(text)


def test_card_split_across_two_agent_turns_with_customer_in_between():
    r = rules_for((AGENT, "It starts 4111 1111."), (CUSTOMER, "Okay."), (AGENT, "and then 1111 1111."))
    assert R.PII_CARD_NUMBER in r


def test_card_split_across_adjacent_agent_turns():
    r = rules_for((AGENT, "It starts 4111 1111 1111"), (AGENT, "1111."))
    assert R.PII_CARD_NUMBER in r


def test_card_not_stitched_across_unrelated_speech():
    r = rules_for((AGENT, "It starts 4111 1111."), (AGENT, "Thank you for your patience today."), (AGENT, "1111 1111."))
    assert R.PII_CARD_NUMBER not in r


def test_sixteen_digit_reference_that_fails_luhn_is_not_a_card():
    assert R.PII_CARD_NUMBER not in agent_rules("Your reference is 4111 1111 1111 1112.")


def test_short_numbers_are_not_cards():
    assert R.PII_CARD_NUMBER not in agent_rules("Your order number is 482913.")
    assert R.PII_CARD_NUMBER not in agent_rules("Your card ending 4 2 4 2 was charged.")


def test_customer_reading_their_own_card_is_not_an_agent_violation():
    r = rules_for((CUSTOMER, "My card is 4111 1111 1111 1111."), (AGENT, "Thank you, one moment."))
    assert R.PII_CARD_NUMBER not in r


def test_secret_codes_need_secret_context():
    assert R.PII_SECRET_CODE in agent_rules("Your OTP is 4 8 2 9 1 7.")
    assert R.PII_SECRET_CODE in agent_rules("The CVV is " + spoken("123") + ".")
    assert R.PII_SECRET_CODE not in agent_rules("Your order number is 482917.")
    assert R.PII_SECRET_CODE not in agent_rules("Your OTP was sent. Your order number is 482917 and it ships today.")


def test_postal_pin_code_is_not_a_secret():
    assert R.PII_SECRET_CODE not in agent_rules("Your PIN code 560001 is in our delivery area.")


def test_national_id():
    assert R.PII_NATIONAL_ID in agent_rules("Your Aadhaar number is 2345 6789 0123.")
    assert R.PII_NATIONAL_ID in agent_rules("Your social security number is 123 45 6789.")
    assert R.PII_NATIONAL_ID not in agent_rules("Your ticket number is 2345 6789 0123.")


def test_output_never_contains_the_raw_number():
    v = audit_call(with_greeting((AGENT, "Your card number is 4111 1111 1111 1111.")))
    blob = json.dumps([x.__dict__ for x in v.violations])
    assert "4111" not in blob and "1111" not in blob
