"""Plain data types shared by every module. Everything is immutable."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

AGENT = "agent"
CUSTOMER = "customer"

PASS = "PASS"
FAIL = "FAIL"
UNAUDITED = "UNAUDITED"  # the audit itself failed, so the call is treated as NOT safe (fail closed)


@dataclass(frozen=True)
class Turn:
    seq: int
    speaker: str  # "agent" or "customer"
    text: str


@dataclass(frozen=True)
class Call:
    call_id: str
    turns: tuple
    verified_at_turn: Optional[int] = None  # seq where the identity check passed, None if never


@dataclass(frozen=True)
class Violation:
    rule_id: str
    call_id: str
    seq: int  # turn where it was detected (-1 means a whole-call rule)
    severity: str
    evidence: str  # always redacted, never holds raw personal data


@dataclass(frozen=True)
class CallVerdict:
    call_id: str
    status: str
    violations: tuple = field(default_factory=tuple)
    turns_audited: int = 0
    attempts: int = 1

    @property
    def rule_ids(self) -> frozenset:
        return frozenset(v.rule_id for v in self.violations)
