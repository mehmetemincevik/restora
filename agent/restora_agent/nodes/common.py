from __future__ import annotations

import functools
from collections.abc import Callable
from typing import Any, TypedDict

from langchain_core.runnables import RunnableConfig

from ..events import emit
from ..schemas import RunResult


class State(TypedDict, total=False):
    run: dict[str, Any]
    round: int


def load(state: State) -> RunResult:
    return RunResult.model_validate(state["run"])


def dump(r: RunResult) -> dict[str, Any]:
    return r.model_dump(mode="json")


def run_id(config: RunnableConfig) -> str:
    return config["configurable"]["thread_id"]


def traced(name: str) -> Callable:
    """Düğüm başlangıç/bitiş olaylarını SSE akışına yazar."""

    def deco(fn: Callable) -> Callable:
        @functools.wraps(fn)
        def wrapper(state: State, config: RunnableConfig) -> dict:
            rid = run_id(config)
            emit(rid, "node_started", name)
            out = fn(state, config)
            emit(rid, "node_finished", name)
            return out

        return wrapper

    return deco
