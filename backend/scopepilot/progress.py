"""Lets a caller follow the steps of a run without the chain knowing who listens."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone

# The listener gets the step's record: name, status, timings and token use.
_listener: ContextVar[Callable[[dict], None] | None] = ContextVar("progress_listener", default=None)
_current: ContextVar[dict | None] = ContextVar("progress_step", default=None)


@contextmanager
def listen(listener: Callable[[dict], None]) -> Iterator[None]:
    token = _listener.set(listener)
    try:
        yield
    finally:
        _listener.reset(token)


def usage(input_tokens: int, output_tokens: int) -> None:
    """Add token use to the step that is running."""
    record = _current.get()
    if record:
        record["input_tokens"] += input_tokens
        record["output_tokens"] += output_tokens


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


@contextmanager
def step(name: str) -> Iterator[None]:
    listener = _listener.get()
    if listener is None:
        yield
        return
    record = {"name": name, "status": "running", "started_at": _now(), "ended_at": None,
              "input_tokens": 0, "output_tokens": 0}
    token = _current.set(record)
    listener(dict(record))
    status = "failed"
    try:
        yield
        status = "done"
    finally:
        _current.reset(token)
        listener({**record, "status": status, "ended_at": _now()})
