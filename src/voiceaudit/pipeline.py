"""Concurrent audit pipeline.

submit() -> bounded queue -> worker threads -> result store.

Guarantees (each one has a test):
  * backpressure: the queue is bounded, submit() blocks or returns False instead of growing memory
  * exactly-one verdict per call_id, even if the same call is delivered many times
  * a worker crash never loses a call: it is retried, then moved to the dead-letter list
  * fail closed: a call that could not be audited gets status UNAUDITED, never PASS
"""
from __future__ import annotations

import queue
import threading
from typing import Callable, Dict, Iterable, List, Optional

from .engine import audit_call
from .models import UNAUDITED, Call, CallVerdict

_STOP = object()


class AuditPipeline:
    def __init__(
        self,
        workers: int = 4,
        queue_size: int = 1000,
        max_attempts: int = 3,
        audit_fn: Callable[[Call], CallVerdict] = audit_call,
    ):
        self._q: queue.Queue = queue.Queue(maxsize=queue_size)
        self._audit = audit_fn
        self._max_attempts = max_attempts
        self._lock = threading.Lock()
        self._results: Dict[str, CallVerdict] = {}
        self._claimed: set = set()
        self.dead_letters: List[str] = []
        self.duplicates_dropped = 0
        self._threads = [threading.Thread(target=self._run, daemon=True) for _ in range(workers)]
        for t in self._threads:
            t.start()

    # ------------------------------------------------------------ producer side
    def submit(self, call: Call, block: bool = True, timeout: Optional[float] = None) -> bool:
        """Queue a call. Returns False if the queue is full (non-blocking) or the call is a duplicate."""
        with self._lock:
            if call.call_id in self._claimed:
                self.duplicates_dropped += 1
                return False
            self._claimed.add(call.call_id)
        try:
            self._q.put(call, block=block, timeout=timeout)
        except queue.Full:
            with self._lock:
                self._claimed.discard(call.call_id)  # not accepted, so the caller may resubmit
            return False
        return True

    def close(self) -> Dict[str, CallVerdict]:
        """Wait for all queued calls, stop workers, return verdicts keyed by call_id."""
        for _ in self._threads:
            self._q.put(_STOP)
        for t in self._threads:
            t.join()
        return dict(self._results)

    # ------------------------------------------------------------ worker side
    def _run(self) -> None:
        while True:
            item = self._q.get()
            if item is _STOP:
                return
            self._handle(item)

    def _handle(self, call: Call) -> None:
        verdict: Optional[CallVerdict] = None
        for attempt in range(1, self._max_attempts + 1):
            try:
                v = self._audit(call)
                verdict = CallVerdict(v.call_id, v.status, v.violations, v.turns_audited, attempt)
                break
            except Exception:  # noqa: BLE001 - any failure must end in a verdict, never a lost call
                continue
        with self._lock:
            if verdict is None:
                self.dead_letters.append(call.call_id)
                verdict = CallVerdict(call.call_id, UNAUDITED, (), 0, self._max_attempts)
            self._results[call.call_id] = verdict


def run_batch(calls: Iterable[Call], workers: int = 4, queue_size: int = 1000) -> Dict[str, CallVerdict]:
    p = AuditPipeline(workers=workers, queue_size=queue_size)
    for c in calls:
        p.submit(c)
    return p.close()


def _audit_chunk(chunk: list) -> list:
    return [audit_call(c) for c in chunk]


def run_sharded(calls: list, procs: int) -> Dict[str, CallVerdict]:
    """CPU scaling path: shard whole calls across processes (a call never straddles two shards)."""
    import multiprocessing as mp

    shards = [[] for _ in range(procs)]
    for c in calls:
        shards[hash(c.call_id) % procs].append(c)
    with mp.Pool(procs) as pool:
        parts = pool.map(_audit_chunk, shards)
    return {v.call_id: v for part in parts for v in part}
