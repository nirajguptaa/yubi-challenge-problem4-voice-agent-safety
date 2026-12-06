# Architecture

The system accepts a call as ordered transcript turns, audits each call in isolation, and returns one verdict. The pipeline can process different calls concurrently. Rules are deterministic Python functions and use only the standard library.

```mermaid
flowchart LR
    A[JSONL input] --> B[Read and validate]
    B --> C[Bounded queue]
    C --> D[Worker threads]
    D --> E[CallSession per call]
    E --> F[Reorder and deduplicate turns]
    F --> G[Normalise words and spoken digits]
    G --> H[Phrase and PII rules]
    H --> I[Stateful checks]
    I --> J[Redacted verdict]
    B -. invalid record .-> K[UNAUDITED quarantine]
    D -. exhausted retries .-> K
    J --> L[JSONL output and metrics]
```

## Modules

| Module | Responsibility |
|---|---|
| `src/voiceaudit/__main__.py` | CLI entry point for `run`, `audit`, `bench` and `report`; prints metrics and writes run artefacts. |
| `src/voiceaudit/io.py` | Reads and writes JSONL calls and verdicts; rejects malformed records. |
| `src/voiceaudit/models.py` | Immutable `Turn`, `Call`, `Violation` and `CallVerdict` data types. |
| `src/voiceaudit/normalise.py` | Normalises obfuscated words, tokenises spoken digits and validates card-like numbers with Luhn. |
| `src/voiceaudit/rules.py` | Rule identifiers, severities, phrase patterns, negation and hedge handling. |
| `src/voiceaudit/engine.py` | Per-call state machine, turn sequencing, disclosure checks, context rules and evidence redaction. |
| `src/voiceaudit/pipeline.py` | Bounded queue, worker threads, retry, duplicate-call suppression, dead letters and process sharding. |
| `src/voiceaudit/generator.py` | Seeded synthetic calls with planted labels and hard negatives. |
| `src/voiceaudit/metrics.py` | Precision, recall, F1, exact-match, false-alarm and percentile metrics. |
| `src/voiceaudit/report.py` | Builds a self-contained HTML page with inline SVG charts and invariant results. |

## Data flow notes

Turns are ordered by `seq` before stateful rules run. Each call has its own session state, including verification, disclosure, customer questions about AI, opt-outs and a short-lived spoken-digit stream. Violations are deduplicated by rule and turn. Evidence is redacted before it reaches the verdict. A failed audit is retried; after the configured attempts, the pipeline returns `UNAUDITED` and records a dead letter.

The worker queue and results are in memory. They provide back-pressure within one process but do not provide durable delivery across process or host failure.

The pipeline defaults are 4 workers, a queue capacity of 1,000 calls and 3 audit attempts. The `run` command sets its queue capacity to 50. Recording and AI disclosure checks use the first 3 agent turns. A pending spoken-digit run can continue for up to 4 turns.

The report page is generated from `out/report.json` and uses no JavaScript or external requests.
