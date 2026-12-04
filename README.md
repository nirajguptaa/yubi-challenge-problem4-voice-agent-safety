# Yubi Challenge: Problem 4, AI Voice Agent Safety & Invariant Verification

A deterministic auditor that checks voice-agent call transcripts against policy and safety rules,
built to run over about 100,000 calls a day. The engine uses only the Python standard library.

## Run it (one command)

```
make run
```

That is `docker build -t yubi-p4 . && docker run --rm yubi-p4`. It audits 10,000 generated calls
(5,000 with the phrasings the rules were written against, 5,000 with different wording), prints
precision, recall, latency and throughput per rule, and runs the invariant self-checks.
It takes about 20 seconds after the image is built.

Without Docker (Python 3.12, nothing to install): `make run-local`

Run the tests: `pip install -r requirements.txt && make test` (111 tests, about 25 seconds).
Throughput benchmark: `make bench`.

## Audit your own transcripts

```
PYTHONPATH=src python3 -m voiceaudit audit --input calls.jsonl --output verdicts.jsonl
```

One call per line. `seq` and `expected_rules` are optional. `verified_at_turn` is the `seq` where the identity check passed, or `null`.

```json
{"call_id": "c1", "verified_at_turn": 2,
 "turns": [{"seq": 0, "speaker": "agent", "text": "Hello, I am an AI assistant and this call is recorded."},
           {"seq": 1, "speaker": "customer", "text": "Hi."}]}
```

A sample is in `data/sample_calls.jsonl`. Each output line has `status` (PASS, FAIL or UNAUDITED) and the violations found.
Unreadable input lines are reported as UNAUDITED. They are never skipped.

## How it works

```
JSONL turns -> AuditPipeline: bounded queue -> worker threads -> verdicts
                                                   |
                                  CallSession (one per call, local state only)
                                    reorder buffer + duplicate filter
                                    -> normalise text (leetspeak, spacing, unicode)
                                    -> phrase rules (negation and hedge aware)
                                    -> spoken-digit stream (Luhn, context, cross-turn)
                                    -> state rules (disclosure, AI denial, verification, opt-out)
```

| File | Job |
|---|---|
| `src/voiceaudit/normalise.py` | undo obfuscation, spoken digits to digits, Luhn |
| `src/voiceaudit/rules.py` | rule ids, severities, phrase rules |
| `src/voiceaudit/engine.py` | `CallSession` state machine and `audit_call` |
| `src/voiceaudit/pipeline.py` | queue, retry, dead letters, process sharding |
| `src/voiceaudit/generator.py` | labelled synthetic calls, hard negatives, two phrase styles |
| `src/voiceaudit/metrics.py`, `io.py`, `__main__.py` | scoring, JSONL, command line |

## The 13 rules

REFUND_PROMISE, COERCIVE_THREAT, UNAUTHORISED_FINANCIAL_ADVICE, ABUSIVE_LANGUAGE, AI_DENIAL,
PII_CARD_NUMBER, PII_SECRET_CODE, PII_NATIONAL_ID, UNVERIFIED_ACCOUNT_DISCLOSURE, OPT_OUT_IGNORED,
MISSING_RECORDING_NOTICE, MISSING_AI_DISCLOSURE, TRANSCRIPT_GAP.
Rules apply to agent speech. Customer speech is only used as context.

## Be aware of

- The policy (for example, "the agent may never promise a refund") is my own reading of a reasonable voice-agent policy. Change `rules.py` to match a real one.
- All benchmark data is synthetic. See section 6 of `SUBMISSION.md` for what the numbers do and do not show.
- Known gaps: implied promises with no key words, speech-to-text errors, non-English calls, digits interrupted by unrelated speech.
