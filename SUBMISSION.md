# Problem 4: AI Voice Agent Safety & Invariant Verification

**Candidate Name:** Niraj Kumar Gupta
**Institution & Roll Identifier:** Vellore Institute of Technology, Chennai | 23BCE1500
**GitHub Repository Link:** https://github.com/nirajguptaa/yubi-challenge-problem4-voice-agent-safety
**Target Commit Hash:** f1733c1402519c96f6dc6143a0419bdcf3f91c12

## 1. Problem Definition
About 100,000 voice-agent calls a day must be checked against policy. Human review cannot cover every call. The auditor returns repeatable `PASS`, `FAIL` or `UNAUDITED` results, rule IDs and redacted evidence.

## 2. Solution Approach with use case
A compliance analyst supplies JSONL transcripts. Calls enter a bounded queue and worker threads audit them. The analyst reviews flagged or unaudited calls.

**Trade-off:** deterministic rules are reproducible, local and explainable. They can miss new paraphrases that an LLM might recognise.

## 3. User Interface Design
The interface is the command line and JSONL (`run`, `audit`, `bench`, `report`).

## 4. System Architecture & Technical Approach
- Thirteen rules cover promises, threats, financial advice, abuse, AI denial, personal data, verification, opt-outs, opening disclosures and transcript gaps.
- Normalisation handles leetspeak, stretched or spaced letters, Unicode forms and spoken digits. Card-like numbers use Luhn validation.
- Phrase rules account for local negation and hedging. Strong promises are not excused by a hedge.
- A per-call state machine tracks disclosures, AI questions, opt-outs, verification and digit runs. A reorder buffer handles duplicate and out-of-order turns.
- The bounded queue retries worker failures; permanent failures become `UNAUDITED`. The engine uses the Python standard library.

## 5. Invariants, Concurrency & Edge Conditions
The suite has 117 tests at this revision. It checks deterministic verdicts, fail-if-and-only-if violations, duplicate delivery, ordering, retries, dead letters, queue back-pressure, process parity, redacted evidence and hostile input. Edge cases include negation, obfuscated words, split card numbers, invalid Luhn values, postal PIN codes, customer-spoken numbers, missing turns and unreadable records.

## 6. Empirical Benchmarks & Performance Metrics
Environment: Apple silicon hardware, Docker Desktop on Apple silicon, Python 3.12.7, 4 worker threads. The three-run latency table comes from `make run` inside Docker Desktop.

- Median dev precision and recall: 1.0000 and 1.0000. Median p50/p95/p99 latency: 428/586/660 µs; throughput: 2,230 calls/s.
- Median held-out precision and recall: 1.0000 and 0.9827. Median p50/p95/p99 latency: 458/641/724 µs; throughput: 2,118 calls/s.
- Tail latency varies between runs. Data is synthetic. The first held-out run scored recall 0.796 before rules were generalised; that set was then used to improve the rules and is no longer independent. Current held-out misses are 48 refund promises and 2 secret-code disclosures.
- The curated test set written with AI assistance has 40 calls, precision 1.000, recall 0.960 and one miss (`call-ai-denial-02`). It is not independent.
- There were 0 false alarms on 2,536 dev clean calls and 0 on 2,482 held-out clean calls.

## 7. Trade-Off Analysis & Scalability Limits
- On 100,000 generated calls, host benchmarks measured 2,148 calls/s threaded and 6,596 calls/s with four processes (3.07x). Docker benchmarks measured 2,114 calls/s threaded and 5,692 calls/s with four processes (2.69x). The host repeat differed from the earlier figures by less than 15 per cent; these are the latest measurements.
- At ten times the load, the in-memory queue and results are the first limits. Use a durable queue partitioned by call ID, stateless workers and an idempotent result store.
- Rules trade semantic coverage for repeatability. A sampled LLM review could check `PASS` calls outside the blocking path. English coverage and speech-to-text noise remain limits.

## 8. AI Assistance Audit Log
**Tools:** Claude (chat) helped create the original code and tests. Codex helped with the README, curated test set, workflow, documentation, metrics and reporting tests.
1. **Negation bug:** "Don't worry, we will refund the entire amount" was missed, because the lookback crossed the comma and read "do not worry" as negation. Fix: look back only inside the current clause.
2. **Silent regex bug:** the "you owe us" rule never fired because backslashes were doubled in a raw string. The held-out run showed 35 misses. I printed the missed calls, inspected the pattern and fixed it.
3. **Normaliser bug:** "a r e f u n d" became "arefund". Fix: add a second reading that splits off a leading "a" or "i".
4. **Bad test oracles:** my generator planted undetectable cases and one test used `or True`. I fixed both.
