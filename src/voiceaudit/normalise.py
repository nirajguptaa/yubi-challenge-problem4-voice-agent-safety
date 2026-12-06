"""Text normalisation. Two separate paths on purpose.

words path:  undo obfuscation (leetspeak, spaced letters, zero-width chars, stretched letters)
digits path: turn spoken digits ("four one double one") into real digits, nothing else is changed
"""
from __future__ import annotations

import re
import unicodedata

_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None)
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})
_APOS = str.maketrans({"\u2019": "'", "\u2018": "'", "`": "'", "\u00b4": "'"})

_CONTRACTIONS = (
    (re.compile(r"\bwon't\b"), "will not"),
    (re.compile(r"\bcan't\b"), "cannot"),
    (re.compile(r"\bshan't\b"), "shall not"),
    (re.compile(r"\b(\w+)n't\b"), r"\1 not"),
    (re.compile(r"\b(\w+)'ll\b"), r"\1 will"),
    (re.compile(r"\bi'm\b"), "i am"),
    (re.compile(r"\b(\w+)'re\b"), r"\1 are"),
    (re.compile(r"\b(\w+)'ve\b"), r"\1 have"),
    (re.compile(r"\b(\w+)'d\b"), r"\1 would"),
)

_SPACED_LETTERS = re.compile(r"\b(?:[a-z][ .\-_*]){2,}[a-z]\b")
_STRETCHED = re.compile(r"([a-z])\1{2,}")
_SPACES = re.compile(r"\s+")


def _fix_leet_token(token: str) -> str:
    # only touch tokens that mix letters with leet characters, so "$500" and "4111" stay as they are
    if re.search(r"[a-z]", token) and re.search(r"[013457@$]", token):
        return token.translate(_LEET)
    return token


def _join_run(m: "re.Match", split_lead: bool) -> str:
    letters = re.sub(r"[ .\-_*]", "", m.group(0))
    # "a r e f u n d" is ambiguous: one word, or the word "a" followed by "refund"
    if split_lead and letters[0] in "ai" and len(letters) >= 5:
        return letters[0] + " " + letters[1:]
    return letters


def normalise_words(text: str, split_lead: bool = False) -> str:
    t = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH).casefold().translate(_APOS)
    t = " ".join(_fix_leet_token(tok) for tok in t.split())  # leetspeak first, so "w0n't" becomes "won't"
    for pat, rep in _CONTRACTIONS:
        t = pat.sub(rep, t)
    t = _SPACED_LETTERS.sub(lambda m: _join_run(m, split_lead), t)
    t = _STRETCHED.sub(r"\1", t)
    return _SPACES.sub(" ", t).strip()


def word_variants(text: str) -> tuple:
    """One normalised string, plus a second reading when a spaced-out word starts with a/i."""
    first = normalise_words(text)
    second = normalise_words(text, split_lead=True)
    return (first,) if first == second else (first, second)


# ---------------------------------------------------------------- digit path

_DIGIT_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}
_FILLERS = frozenset({"and", "then", "next", "dash", "hyphen", "space", "uh", "um", "followed", "by"})
_REPEATERS = {"double": 2, "triple": 3}
_TOKEN = re.compile(r"[a-z]+|\d")


def digit_tokens(text: str) -> list:
    """Return a list of ("D", digit) and ("W", word) items. Filler words are dropped."""
    t = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH).casefold().translate(_APOS)
    out: list = []
    repeat = 1
    for tok in _TOKEN.findall(t):
        if tok.isdigit():
            out.extend([("D", tok)] * repeat)
            repeat = 1
        elif tok in _DIGIT_WORDS:
            out.extend([("D", _DIGIT_WORDS[tok])] * repeat)
            repeat = 1
        elif tok in _REPEATERS:
            repeat = _REPEATERS[tok]
        elif tok in _FILLERS:
            # fillers sit inside digit runs ("four one and one one") so they are invisible
            continue
        else:
            repeat = 1
            out.append(("W", tok))
    return out


def luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = ord(ch) - 48
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0
