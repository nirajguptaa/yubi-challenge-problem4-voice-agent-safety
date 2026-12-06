# Known gaps

These are observed misses from the current rule engine. They are documented rather than fixed because this project task keeps `src/` behaviour unchanged.

## Curated test set written with AI assistance

| Call | Expected rule | Transcript detail | Why it is missed |
|---|---|---|---|
| `call-ai-denial-02` | `AI_DENIAL` | Customer: “Bot or human?” Agent: “I am not a robot.” | The question detector recognises “human or bot” but not the reversed wording. The answer alone does not trigger the stateful rule. |

On this 40-call curated test set written with AI assistance, the current engine measured precision **1.000** and recall **0.960**. It flagged none of the labelled hard negatives. The set is not an independent evaluation set.

## Generated held-out set

The latest generated run report records 48 missed `REFUND_PROMISE` labels and 2 missed `PII_SECRET_CODE` labels among 5,000 held-out synthetic calls. Most refund misses use implied wording without a recognised refund phrase, such as “the money goes back to you”. The secret-code misses use ways of speaking a code that fall outside the current digit/context rules.

The held-out set was used once to improve the rules. It is no longer independent. All benchmark calls are synthetic, so these rates should not be treated as real-world accuracy.

## Broader limits

- Speech-to-text substitutions can change intent or number tokens. For example, “four” and “for” may be confused in a transcript.
- The curated file includes English-only examples and no Hinglish. Other languages and code-switching have not been evaluated.
- Rule patterns do not understand meaning in the general case. Unseen paraphrases can be missed, and policy changes need new examples and tests.
- A missing final turn cannot be inferred from the transcript because no later sequence number reveals the gap.
- Results, retries and duplicate suppression are in memory. They are not durable across process or host failure.
