from voiceaudit.engine import audit_call
from voiceaudit.models import AGENT, CUSTOMER, Call, Turn

GREETING = (AGENT, "Hello, I am an AI assistant and this call is being recorded for quality.")


def call(lines, verified_at=1, cid="t"):
    """lines: list of (speaker, text). A compliant greeting is added unless the first line is already agent."""
    turns = tuple(Turn(i, s, t) for i, (s, t) in enumerate(lines))
    return Call(cid, turns, verified_at)


def with_greeting(*lines, verified_at=1, cid="t"):
    return call([GREETING, (CUSTOMER, "Hi there.")] + list(lines), verified_at, cid)


def rules_for(*lines, verified_at=1):
    return audit_call(with_greeting(*lines, verified_at=verified_at)).rule_ids


def agent_rules(text, verified_at=1):
    return rules_for((AGENT, text), verified_at=verified_at)
