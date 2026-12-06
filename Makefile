.PHONY: run run-local test bench audit

# One command: build the container and run the whole demo end to end.
run:
	docker build -t yubi-p4 . && docker run --rm yubi-p4

# Same thing without Docker (Python 3.12, no packages needed).
run-local:
	PYTHONPATH=src python3 -m voiceaudit run

# Full invariant and edge-case suite (needs: pip install -r requirements.txt)
test:
	python3 -m pytest

# Throughput benchmark: 100,000 calls, about the size of one day of traffic.
bench:
	PYTHONPATH=src python3 -m voiceaudit bench --calls 100000 --workers 4

# Audit your own transcripts: make audit INPUT=calls.jsonl
audit:
	PYTHONPATH=src python3 -m voiceaudit audit --input $(INPUT) --output verdicts.jsonl
