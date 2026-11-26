import json
from contextlib import contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from threading import Event, Lock
from time import monotonic_ns
from uuid import uuid4

from .storage import RunScope

PAIR_WINDOW_NS = 2_000_000_000
DEFAULT_OBSERVATIONS = Path("artifacts/p25/submissions.ndjson")


def form_reference(form_id: str) -> str:
    return sha256(form_id.encode("ascii")).hexdigest()


@dataclass
class PendingPair:
    deadline_ns: int
    received_second: Event = field(default_factory=Event)


class PairedSubmissions:
    """Observe two identical, authorized requests without holding a database transaction."""

    def __init__(self, observations: Path | None):
        self.path = observations
        self._pending: dict[tuple[str, str, str], PendingPair] = {}
        self._lock = Lock()

    @contextmanager
    def observe(self, scope: RunScope, submission_id: str, payload_digest: str):
        if not scope.observe_pair:
            yield
            return

        key = (scope.token_hash, submission_id, payload_digest)
        fact = {
            "run_id": scope.run_id,
            "request_id": uuid4().hex,
            "submission_id": submission_id,
            "payload_digest": payload_digest,
        }
        with self._lock:
            arrived_ns = monotonic_ns()
            self._write({**fact, "event": "accepted", "time_ns": arrived_ns})
            waiting = self._pending.get(key)
            is_first = waiting is None
            if waiting is None:
                waiting = PendingPair(arrived_ns + PAIR_WINDOW_NS)
                self._pending[key] = waiting
            elif arrived_ns <= waiting.deadline_ns:
                waiting.received_second.set()

        try:
            yield
            if is_first:
                seconds_left = max(0, waiting.deadline_ns - monotonic_ns()) / 1_000_000_000
                waiting.received_second.wait(seconds_left)
            with self._lock:
                self._write({**fact, "event": "response_ready", "time_ns": monotonic_ns()})
        finally:
            if is_first:
                with self._lock:
                    self._pending.pop(key, None)

    def _write(self, fact: dict) -> None:
        if self.path is not None:
            with self.path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(fact, separators=(",", ":")) + "\n")
