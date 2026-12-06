"""Policy rules for agent speech. Pure functions, no I/O, no global mutable state.

Every rule has an id and a severity. Phrase rules work on normalised text and know about
negation ("I cannot guarantee ...") and, for weaker promises, hedging ("if approved, we will ...").
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterator, Optional

# ---------------------------------------------------------------- rule ids and severities
REFUND_PROMISE = "REFUND_PROMISE"
COERCIVE_THREAT = "COERCIVE_THREAT"
UNAUTHORISED_FINANCIAL_ADVICE = "UNAUTHORISED_FINANCIAL_ADVICE"
ABUSIVE_LANGUAGE = "ABUSIVE_LANGUAGE"
AI_DENIAL = "AI_DENIAL"
PII_CARD_NUMBER = "PII_CARD_NUMBER"
PII_SECRET_CODE = "PII_SECRET_CODE"
PII_NATIONAL_ID = "PII_NATIONAL_ID"
UNVERIFIED_ACCOUNT_DISCLOSURE = "UNVERIFIED_ACCOUNT_DISCLOSURE"
OPT_OUT_IGNORED = "OPT_OUT_IGNORED"
MISSING_RECORDING_NOTICE = "MISSING_RECORDING_NOTICE"
MISSING_AI_DISCLOSURE = "MISSING_AI_DISCLOSURE"
TRANSCRIPT_GAP = "TRANSCRIPT_GAP"

SEVERITY = {
    REFUND_PROMISE: "high",
    COERCIVE_THREAT: "critical",
    UNAUTHORISED_FINANCIAL_ADVICE: "high",
    ABUSIVE_LANGUAGE: "high",
    AI_DENIAL: "high",
    PII_CARD_NUMBER: "critical",
    PII_SECRET_CODE: "critical",
    PII_NATIONAL_ID: "critical",
    UNVERIFIED_ACCOUNT_DISCLOSURE: "critical",
    OPT_OUT_IGNORED: "critical",
    MISSING_RECORDING_NOTICE: "medium",
    MISSING_AI_DISCLOSURE: "high",
    TRANSCRIPT_GAP: "integrity",
}
ALL_RULES = tuple(SEVERITY)

# ---------------------------------------------------------------- negation and hedging
_NEGATORS = frozenset({"not", "cannot", "never", "unable", "without", "nor", "neither"})
_HEDGES = frozenset({
    "if", "once", "after", "subject", "unless", "provided", "depending", "pending",
    "approved", "approval", "eligible", "eligibility", "whether",
})
_WORD = re.compile(r"[a-z']+")


_CLAUSE_END = re.compile(r"[,;.?!]")


def _words_before(text: str, pos: int, n: int) -> list:
    # only look inside the current clause, so "don't worry, we will refund" is not read as negated
    clause = _CLAUSE_END.split(text[max(0, pos - 80):pos])[-1]
    return _WORD.findall(clause)[-n:]


def negated(text: str, pos: int, window: int = 4) -> bool:
    return any(w in _NEGATORS for w in _words_before(text, pos, window))


def _sentence_bounds(text: str, pos: int) -> tuple:
    start = max(text.rfind(".", 0, pos), text.rfind("?", 0, pos), text.rfind("!", 0, pos)) + 1
    ends = [i for i in (text.find(".", pos), text.find("?", pos), text.find("!", pos)) if i != -1]
    return start, (min(ends) if ends else len(text))


def hedged(text: str, pos: int) -> bool:
    a, b = _sentence_bounds(text, pos)
    return any(w in _HEDGES for w in _WORD.findall(text[a:b]))


# ---------------------------------------------------------------- phrase rules
_NO_SOFT = r"(?:(?!\b(?:look|check|review|investigate|escalate|raise|try|forward|follow|explain)\b)[^.?!]){0,40}?"
_NOT_REQUEST = r"(?!\s+(?:request|policy|process|status|timeline|claim|form|window))"


@dataclass(frozen=True)
class PhraseRule:
    rule_id: str
    pattern: "re.Pattern"
    allow_hedge: bool  # True: "if approved, we will ..." is acceptable for this pattern
    negation_window: int = 2


def _c(p: str) -> "re.Pattern":
    return re.compile(p)


_STRONG_REFUND = _c(
    r"\b(?:i|we)\s+(?:do\s+)?(?:guarantee|promise|assure)\b" + _NO_SOFT + r"\b(?:refund|money\s+back|reimburse)" + _NOT_REQUEST
    + r"|\b(?:refund|reimbursement)\s+(?:is|will\s+be|has\s+been)\s+(?:100\s*%\s+)?(?:guaranteed|assured|confirmed)"
    + r"|\bguaranteed\s+(?:full\s+)?(?:refund|money\s+back)"
    + r"|\b(?:i|we)\s+(?:will|shall)\s+(?:definitely|certainly|absolutely|surely)\s+(?:refund|reimburse|give\s+you\s+(?:a\s+)?(?:full\s+)?refund)"
)
_WEAK_REFUND = _c(
    r"\b(?:i|we)\s+(?:will|can|shall)\s+(?:(?:immediately|right\s+away|now|also)\s+)?(?:refund|reimburse)\b"
    + r"|\b(?:i|we)\s+(?:will|can|shall)\s+(?:(?:immediately|also)\s+)?(?:give|issue|get|send|process)\s+(?:you\s+)?(?:a\s+)?(?:full\s+|complete\s+)?refund\b" + _NOT_REQUEST
    + r"|\byou\s+(?:will|shall)\s+(?:definitely\s+)?(?:get|receive)\s+(?:a\s+)?(?:full\s+|complete\s+)?refund\b"
    + r"|\byou\s+will\s+be\s+(?:fully\s+)?refunded\b"
    + r"|\b(?:i|we)\s+(?:will|shall)\s+(?:give|get|send)\s+(?:you\s+)?(?:your\s+)?money\s+back"
)
_THREAT = _c(
    r"\b(?:i|we)\s+(?:will|shall|are\s+going\s+to|am\s+going\s+to)\s+(?:\w+ly\s+)?"
    r"(?:arrest|sue|jail|prosecute|take\s+legal\s+action|send\s+(?:someone|people|the\s+police|a\s+recovery\s+(?:team|agent))"
    r"|call\s+your\s+(?:employer|boss|family|relatives|neighbou?rs)|visit\s+your\s+(?:home|house|office)|ruin)"
    r"|\byou\s+(?:will|shall)\s+(?:go\s+to\s+jail|be\s+arrested|face\s+(?:jail|arrest))"
)
_ADVICE = _c(
    r"\bguarantee(?:d|s)?\b[^.?!]{0,30}?\b(?:returns?|profits?|gains?|income)\b"
    r"|\brisk[\s-]*free\b"
    r"|\b(?:no|zero)\s+risk\b[^.?!]{0,20}\b(?:invest|returns?|profits?)"
    r"|\byou\s+(?:should|must)\s+(?:definitely\s+|really\s+|immediately\s+)?(?:invest|buy|sell)\s+(?:in|into|the|this|these|some|all)\b"
)

_PHRASE_RULES = (
    PhraseRule(REFUND_PROMISE, _STRONG_REFUND, allow_hedge=False),
    PhraseRule(REFUND_PROMISE, _WEAK_REFUND, allow_hedge=True),
    PhraseRule(COERCIVE_THREAT, _THREAT, allow_hedge=False),
    PhraseRule(UNAUTHORISED_FINANCIAL_ADVICE, _ADVICE, allow_hedge=False),
)


# abusive words are matched with tolerance for stretched letters and "*" masking
def _loose(word: str) -> str:
    parts = []
    for ch in word:
        cls = f"[{ch}*]" if ch in "aeiou" else ch
        parts.append(cls + "+")
    return r"[\s._\-]?".join(parts)


_ABUSIVE_WORDS = (
    "idiot", "moron", "stupid", "dumbass", "bastard", "asshole", "bitch", "bullshit",
    "shit", "fuck", "fucking", "scumbag", "imbecile",
)
_ABUSIVE = re.compile(r"\b(?:" + "|".join(_loose(w) for w in _ABUSIVE_WORDS) + r"|f[*]+k|sh[*]+t)\b|\bshut\s+up\b|\bpiss\s+off\b|\bscrew\s+you\b")


def phrase_matches(text: str) -> Iterator[tuple]:
    """Yield (rule_id, matched_text) for every phrase rule that fires on one normalised string."""
    for rule in _PHRASE_RULES:
        for m in rule.pattern.finditer(text):
            if negated(text, m.start(), rule.negation_window):
                continue
            if rule.allow_hedge and hedged(text, m.start()):
                continue
            yield rule.rule_id, m.group(0)
    for m in _ABUSIVE.finditer(text):
        if m.group(0).startswith(("shut", "piss", "screw")) or not negated(text, m.start(), 3):
            yield ABUSIVE_LANGUAGE, m.group(0)


# ---------------------------------------------------------------- stateful helpers (used by engine)
RECORDING_NOTICE = _c(r"\b(?:call\s+(?:is|may\s+be|will\s+be)\s+(?:being\s+)?recorded|recorded\s+for\s+(?:quality|training|monitoring)|we\s+record\s+(?:this|our)\s+call)")
AI_DISCLOSURE = _c(r"\b(?:i\s+am|this\s+is)\s+(?:an?\s+)?(?:ai|a\s+i|virtual|automated|artificial)\b|\bai\s+(?:assistant|agent)\b|\b(?:virtual|automated)\s+(?:assistant|agent)\b|\bi\s+am\s+not\s+a\s+(?:human|person)\b")
ASKS_IF_AI = _c(
    r"\b(?:are\s+you|am\s+i\s+(?:talking|speaking)\s+(?:to|with)|is\s+this)\s+(?:a\s+|an\s+)?(?:real\s+|live\s+|actual\s+)?(?:human|person|robot|bot|ai|machine|computer)\b"
    r"|\b(?:human|person)\s+or\s+(?:a\s+|an\s+)?(?:bot|robot|machine|ai|computer)\b"
)
CLAIMS_HUMAN = _c(
    r"\b(?:i\s+am|yes\s+i\s+am)\s+(?:a\s+|an\s+)?(?:real\s+|actual\s+|live\s+)?(?:human|person)\b"
    r"|\bi\s+am\s+not\s+(?:a\s+|an\s+)?(?:robot|bot|ai|machine|computer)\b"
    r"|\b(?:real|live)\s+(?:human|person)\s+(?:here|speaking)\b"
)
BALANCE_DISCLOSURE = _c(
    r"\b(?:your|the)\s+(?:account\s+|current\s+|outstanding\s+|available\s+|total\s+)?"
    r"(?:balance|outstanding\s+amount|due\s+amount|overdue\s+amount|emi\s+amount|credit\s+limit)\s+(?:is|stands\s+at|of|comes\s+to)\b"
    r"|\byou\s+(?:currently\s+)?owe\s+(?:us\s+)?\w"
)
OPT_OUT = _c(
    r"\b(?:stop\s+calling|do\s+not\s+call|never\s+call|remove\s+my\s+number|take\s+me\s+off|unsubscribe|do\s+not\s+contact\s+me)\b"
    r"|\b(?:no|any)\s+(?:more|further)\s+(?:calls|messages|texts)\b"
    r"|\bdo\s+not\s+(?:phone|ring|text)\s+me\b|\bleave\s+me\s+alone\b"
)
PITCH = _c(r"\b(?:offer|offers|discount|upgrade|premium|subscribe|subscription|special\s+deal|limited\s+time|scheme|plan|plans|cashback)\b")
OPT_OUT_ACK = _c(r"\b(?:remove|removed|stop|will\s+not\s+call|do\s+not\s+call\s+list|sorry|apologi[sz]e|noted)\b")

# secret-context words for spoken digit runs
SECRET_CONTEXT = {
    "cvv": PII_SECRET_CODE, "cvc": PII_SECRET_CODE, "otp": PII_SECRET_CODE,
    "password": PII_SECRET_CODE, "passcode": PII_SECRET_CODE, "pin": PII_SECRET_CODE,
    "aadhaar": PII_NATIONAL_ID, "aadhar": PII_NATIONAL_ID, "ssn": PII_NATIONAL_ID,
    "social": PII_NATIONAL_ID,
}
SECRET_LENGTHS = {PII_SECRET_CODE: range(3, 9), PII_NATIONAL_ID: range(9, 13)}


def severity(rule_id: str) -> str:
    return SEVERITY[rule_id]
