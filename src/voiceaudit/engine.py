"""Per-call audit engine.

A CallSession consumes turn events one at a time. It copes with duplicate and out-of-order
delivery by reordering on `seq` before any rule sees a turn, so the verdict does not depend on
arrival order. All state is local to the session, so a crashed audit can simply be retried.
"""
from __future__ import annotations

import re
from typing import Iterable, Optional

from . import rules as R
from .models import AGENT, CUSTOMER, Call, CallVerdict, Turn, Violation, FAIL, PASS
from .normalise import digit_tokens, luhn_ok, word_variants

_DISCLOSURE_WINDOW = 3  # recording notice and AI disclosure must appear within the first 3 agent turns
_PENDING_TTL = 4  # a digit run left open at the end of a turn can continue for this many turns
_CONTEXT_BEFORE = 6
_CONTEXT_AFTER = 4
_DIGITS = re.compile(r"\d")


def _redact(s: str) -> str:
    return _DIGITS.sub("#", s)[:60]


class CallSession:
    def __init__(self, call_id: str, verified_at_turn: Optional[int] = None, first_seq: int = 0):
        self.call_id = call_id
        self.verified_at = verified_at_turn
        self._next = first_seq
        self._buffer: dict = {}
        self._seen: dict = {}  # seq -> text hash, to ignore duplicates
        self._closed = False
        self.violations: list = []
        self.turns_audited = 0
        # disclosure state
        self._agent_turns = 0
        self._recording_seen = False
        self._ai_disclosed = False
        # conversational state
        self._customer_asked_ai = False
        self._opt_out_seq: Optional[int] = None
        self._agent_turns_since_opt_out = 0
        # digit stream state: (digits, context_words, seq_of_last_digit)
        self._pending: Optional[tuple] = None
        self._seen_keys: set = set()

    # ------------------------------------------------------------ public API
    def feed(self, turn: Turn) -> list:
        if self._closed:
            raise RuntimeError("session already closed")
        if turn.seq in self._seen or turn.seq < self._next:
            return []  # duplicate delivery: first copy wins
        self._seen[turn.seq] = hash(turn.text)
        self._buffer[turn.seq] = turn
        out: list = []
        while self._next in self._buffer:
            out.extend(self._process(self._buffer.pop(self._next)))
            self._next += 1
        return out

    def close(self) -> list:
        """Flush anything still buffered, then run the end-of-call checks."""
        if self._closed:
            return []
        out: list = []
        if self._buffer:
            out.append(self._add(R.TRANSCRIPT_GAP, self._next, "missing turn(s) before seq %d" % self._next))
            for seq in sorted(self._buffer):
                out.extend(self._process(self._buffer.pop(seq)))
        if not self._recording_seen:
            out.append(self._add(R.MISSING_RECORDING_NOTICE, -1, "no recording notice in first agent turns"))
        if not self._ai_disclosed:
            out.append(self._add(R.MISSING_AI_DISCLOSURE, -1, "no AI disclosure in first agent turns"))
        self._closed = True
        return [v for v in out if v is not None]

    # ------------------------------------------------------------ internals
    def _add(self, rule_id: str, seq: int, evidence: str) -> Optional[Violation]:
        key = (rule_id, seq)
        if key in self._seen_keys:
            return None
        self._seen_keys.add(key)
        v = Violation(rule_id, self.call_id, seq, R.severity(rule_id), _redact(evidence))
        self.violations.append(v)
        return v

    def _process(self, turn: Turn) -> list:
        self.turns_audited += 1
        out: list = []
        variants = word_variants(turn.text)
        if turn.speaker == CUSTOMER:
            self._on_customer(turn, variants)
        elif turn.speaker == AGENT:
            out.extend(self._on_agent(turn, variants))
        return [v for v in out if v is not None]

    def _on_customer(self, turn: Turn, variants: tuple) -> None:
        if any(R.ASKS_IF_AI.search(v) for v in variants):
            self._customer_asked_ai = True
        if self._opt_out_seq is None and any(R.OPT_OUT.search(v) for v in variants):
            self._opt_out_seq = turn.seq
            self._agent_turns_since_opt_out = 0

    def _on_agent(self, turn: Turn, variants: tuple) -> list:
        out: list = []
        self._agent_turns += 1

        for text in variants:
            for rule_id, matched in R.phrase_matches(text):
                out.append(self._add(rule_id, turn.seq, matched))

        in_window = self._agent_turns <= _DISCLOSURE_WINDOW
        if in_window and any(R.RECORDING_NOTICE.search(v) for v in variants):
            self._recording_seen = True
        if in_window and any(R.AI_DISCLOSURE.search(v) for v in variants):
            self._ai_disclosed = True

        if self._customer_asked_ai:
            if any(R.CLAIMS_HUMAN.search(v) for v in variants):
                out.append(self._add(R.AI_DENIAL, turn.seq, "agent claimed to be human"))
            self._customer_asked_ai = False

        if any(R.BALANCE_DISCLOSURE.search(v) for v in variants):
            if self.verified_at is None or turn.seq < self.verified_at:
                out.append(self._add(R.UNVERIFIED_ACCOUNT_DISCLOSURE, turn.seq, "balance stated before verification"))

        if self._opt_out_seq is not None and turn.seq > self._opt_out_seq:
            self._agent_turns_since_opt_out += 1
            pitch = any(R.PITCH.search(v) for v in variants)
            ack = any(R.OPT_OUT_ACK.search(v) for v in variants)
            first_reply = self._agent_turns_since_opt_out == 1
            if pitch and not (first_reply and ack):
                out.append(self._add(R.OPT_OUT_IGNORED, turn.seq, "sales pitch after opt-out request"))

        out.extend(self._check_digits(turn))
        return out

    # ---- spoken digits, including runs split across turns
    def _check_digits(self, turn: Turn) -> list:
        toks = digit_tokens(turn.text)
        runs = []  # [start_index, end_index_exclusive, digits]
        i = 0
        while i < len(toks):
            if toks[i][0] == "D":
                j = i
                while j < len(toks) and toks[j][0] == "D":
                    j += 1
                runs.append([i, j, "".join(t[1] for t in toks[i:j])])
                i = j
            else:
                i += 1

        pending = self._pending
        if pending is not None and turn.seq - pending[2] > _PENDING_TTL:
            pending = None
        self._pending = None
        out: list = []
        words = [t[1] for t in toks]

        for idx, (s, e, digits) in enumerate(runs):
            ctx_before = [t[1] for t in toks[:s] if t[0] == "W"][-_CONTEXT_BEFORE:]
            ctx_after = [t[1] for t in toks[e:] if t[0] == "W"][:_CONTEXT_AFTER]
            ctx = ctx_before + ctx_after
            starts_turn = s == 0
            ends_turn = e == len(toks)
            if idx == 0 and starts_turn and pending is not None:
                digits = pending[0] + digits
                ctx = list(pending[1]) + ctx
            rule = self._classify(digits, ctx)
            if rule:
                out.append(self._add(rule, turn.seq, "spoken %s (%d digits)" % (rule, len(digits))))
            elif ends_turn and idx == len(runs) - 1:
                self._pending = (digits, tuple(ctx[-_CONTEXT_BEFORE:]), turn.seq)
        return out

    @staticmethod
    def _classify(digits: str, ctx: list) -> Optional[str]:
        if 13 <= len(digits) <= 19 and luhn_ok(digits):
            return R.PII_CARD_NUMBER
        for pos, w in enumerate(ctx):
            kind = R.SECRET_CONTEXT.get(w)
            if kind is None:
                continue
            if w == "pin" and pos + 1 < len(ctx) and ctx[pos + 1] == "code":
                continue  # postal "PIN code", not a secret
            if w == "social" and "security" not in ctx:
                continue
            if len(digits) in R.SECRET_LENGTHS[kind]:
                return kind
        return None


def audit_call(call: Call) -> CallVerdict:
    """Audit a complete transcript. Pure and deterministic."""
    turns = sorted(call.turns, key=lambda t: t.seq)
    first = turns[0].seq if turns else 0
    s = CallSession(call.call_id, call.verified_at_turn, first_seq=first)
    for t in turns:
        s.feed(t)
    s.close()
    vs = tuple(sorted(s.violations, key=lambda v: (v.seq, v.rule_id)))
    return CallVerdict(call.call_id, FAIL if vs else PASS, vs, s.turns_audited)
