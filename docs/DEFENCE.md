# Defence cheat sheet

## 1. Why use rules instead of an LLM?

Rules give the same verdict for the same transcript.
They are local, low-cost and explainable by rule ID and evidence.
The trade-off is lower recall for new paraphrases; an LLM review could run on sampled passes outside the blocking path.

## 2. What breaks first at ten times the load?

The in-memory queue and result store do not persist across process or host failure.
The GIL also limits CPU scaling for Python threads.
I would partition a durable queue by `call_id`, use stateless workers and write to an idempotent result store.

## 3. How do you handle a worker crash?

The pipeline retries an audit up to its configured attempt limit.
If all attempts fail, it records a dead letter and returns `UNAUDITED`.
That fail-closed result prevents a processing failure from appearing safe.

## 4. How do you avoid overfitting the rules?

Use independently labelled calls from different sources and split by source or time.
Keep hard negatives and report per-rule precision and recall, not just one aggregate score.
The current synthetic held-out set was used once to improve rules, so it is no longer independent.

## 5. How would you add a new rule?

First agree the policy definition, severity and what counts as a violation with reviewers.
Add a pure rule and positive, negative, negation and adversarial tests, then add labelled examples.
Measure its false positives and misses before enabling it in a production policy.

## 6. What if a rule changes during a live call?

Version policies and attach the selected version to each call at intake.
Use a controlled rollout and compare results in shadow mode before enforcing the new rule.
For streaming calls, define whether a call keeps its original version or switches at a safe boundary.

## 7. What if the latency limit becomes stricter?

Measure first by rule and by stage on representative, labelled traffic.
Then profile hot paths, reduce repeated normalisation and use bounded inputs where policy permits.
Keep the latency target in tests, but do not trade away safety coverage without measured review.

## 8. How are personal numbers kept out of evidence?

Rule logic may inspect the transcript, but evidence is passed through a digit-redaction function.
The returned evidence is capped at 60 characters.
Tests check that raw digits do not appear in verdict evidence.

## 9. How do you process out-of-order or duplicate turns?

The call session buffers turns by sequence number and processes them in order.
It ignores repeated sequence numbers, with the first copy taking precedence.
Tests compare reordered and duplicated delivery with direct auditing.

## 10. What is the main accuracy limitation?

Phrase rules can miss a semantic promise with unfamiliar wording or speech-to-text errors.
The synthetic held-out set contains misses, especially implied refund promises, and is not independent.
Next I would test independently labelled real calls and consider sampled second-pass review.
