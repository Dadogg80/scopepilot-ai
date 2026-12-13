"""Lets a caller follow the steps of a run without the chain knowing who listens."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_listener: ContextVar[Callable[[str, str], None] | None] = ContextVar("progress_listener", default=None)


@contextmanager
def listen(listener: Callable[[str, str], None]) -> Iterator[None]:
    token = _listener.set(listener)
    try:
        yield
    finally:
        _listener.reset(token)


@contextmanager
def step(name: str) -> Iterator[None]:
    listener = _listener.get()
    if listener is None:
        yield
        return
    listener(name, "running")
    try:
        yield
    except BaseException:
        listener(name, "failed")
        raise
    listener(name, "done")
