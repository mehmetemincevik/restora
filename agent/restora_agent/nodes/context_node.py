"""Saha bağlamı (AFAD ve iklim) ve yapısal öncelik."""
from __future__ import annotations

from langchain_core.runnables import RunnableConfig

from ..context import build_context
from ..knowledge import get_knowledge
from ..planner import structural_priority
from .common import State, dump, load, traced


@traced("context")
def context(state: State, config: RunnableConfig) -> dict:
    r = load(state)
    r.site_context = build_context(r.project)
    r.structural_priority = structural_priority(get_knowledge(), r.damages, r.site_context)
    return {"run": dump(r)}
