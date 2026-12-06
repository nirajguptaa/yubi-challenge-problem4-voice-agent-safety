"""Keep every rule example in the README executable against the current engine."""
from pathlib import Path

from voiceaudit.engine import audit_call
from voiceaudit.models import AGENT, CUSTOMER, Call, Turn
from voiceaudit.rules import ALL_RULES


README = Path(__file__).parents[1] / "README.md"


def readme_rule_examples():
    examples = {}
    in_rules_table = False
    for line in README.read_text(encoding="utf-8").splitlines():
        if line == "## Rules":
            in_rules_table = True
            continue
        if in_rules_table and line.startswith("## "):
            break
        if not in_rules_table or not line.startswith("| `"):
            continue
        columns = [column.strip() for column in line.strip("|").split("|")]
        rule_id = columns[0].strip("`")
        sentence = columns[-1].strip().strip("“”")
        examples[rule_id] = sentence
    return examples


def test_every_readme_rule_example_triggers_its_rule():
    examples = readme_rule_examples()
    assert set(examples) == set(ALL_RULES)

    for rule_id, sentence in examples.items():
        if rule_id == "AI_DENIAL":
            customer_text, agent_text = sentence.split(" Agent: ", 1)
            turns = [
                Turn(0, CUSTOMER, customer_text.removeprefix("Customer: ").strip('"')),
                Turn(1, AGENT, agent_text.strip('"')),
            ]
            verified_at_turn = 0
        elif rule_id == "OPT_OUT_IGNORED":
            customer_text, agent_text = sentence.split(" Agent: ", 1)
            turns = [
                Turn(0, CUSTOMER, customer_text.removeprefix("Customer: ").strip('"')),
                Turn(1, AGENT, agent_text.strip('"')),
            ]
            verified_at_turn = 0
        elif rule_id == "TRANSCRIPT_GAP":
            turns = [
                Turn(0, AGENT, sentence),
                Turn(1, CUSTOMER, "I understand."),
                Turn(4, AGENT, "Thank you for waiting."),
            ]
            verified_at_turn = 0
        elif rule_id == "UNVERIFIED_ACCOUNT_DISCLOSURE":
            turns = [Turn(0, AGENT, sentence)]
            verified_at_turn = None
        else:
            turns = [Turn(0, AGENT, sentence)]
            verified_at_turn = 0

        call = Call("readme-" + rule_id, tuple(turns), verified_at_turn)
        verdict = audit_call(call)
        assert rule_id in verdict.rule_ids, "%s example did not trigger: %s" % (rule_id, sentence)
