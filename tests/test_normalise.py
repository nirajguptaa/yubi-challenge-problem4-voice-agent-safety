import pytest

from voiceaudit.normalise import digit_tokens, luhn_ok, normalise_words, word_variants


@pytest.mark.parametrize("raw,expected", [
    ("R3FUND", "refund"),
    ("re\u200bfund", "refund"),
    ("refuuuund", "refund"),
    ("r e f u n d", "refund"),
    ("I won\u2019t do that", "i will not do that"),
    ("I can't", "i cannot"),
    ("\uff52\uff45\uff46\uff55\uff4e\uff44", "refund"),  # full-width letters
])
def test_obfuscation_is_undone(raw, expected):
    assert normalise_words(raw) == expected


def test_money_and_plain_numbers_are_not_mangled():
    assert "$500" in normalise_words("pay $500 today")
    assert "4111" in normalise_words("card 4111")


def test_ambiguous_spaced_word_gets_two_readings():
    first, second = word_variants("a r e f u n d")
    assert first == "arefund" and second == "a refund"


def test_clean_text_has_one_reading():
    assert len(word_variants("hello there, how can i help")) == 1


def test_spoken_digits_double_triple_and_fillers():
    toks = digit_tokens("four double one and triple five")
    assert "".join(v for k, v in toks if k == "D") == "411555"


def test_digit_words_and_numerals_mix():
    assert "".join(v for k, v in digit_tokens("4 one 1 dash two") if k == "D") == "4112"


def test_luhn():
    assert luhn_ok("4111111111111111")
    assert not luhn_ok("4111111111111112")
