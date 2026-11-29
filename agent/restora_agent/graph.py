"""LangGraph akışı:
intake → building → damage → context → [ONAY 1] → intervention ⇄ compliance (≤2) → [ONAY 2] → template
"""
from __future__ import annotations

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from .nodes.approvals import damage_review, scenario_selection
from .nodes.building import building
from .nodes.common import State
from .nodes.compliance import compliance, route_after_compliance
from .nodes.context_node import context
from .nodes.damage import damage
from .nodes.intake import intake
from .nodes.intervention import intervention
from .nodes.template_node import template


def build_graph(checkpointer=None):  # noqa: ANN001, ANN201
    g = StateGraph(State)
    g.add_node("intake", intake)
    g.add_node("building", building)
    g.add_node("damage", damage)
    g.add_node("context", context)
    g.add_node("damage_review", damage_review)
    g.add_node("intervention", intervention)
    g.add_node("compliance", compliance)
    g.add_node("scenario_selection", scenario_selection)
    g.add_node("template", template)
    g.add_edge(START, "intake")
    g.add_edge("intake", "building")
    g.add_edge("building", "damage")
    g.add_edge("damage", "context")
    g.add_edge("context", "damage_review")
    g.add_edge("damage_review", "intervention")
    g.add_edge("intervention", "compliance")
    g.add_conditional_edges("compliance", route_after_compliance, {"intervention": "intervention", "scenario_selection": "scenario_selection"})
    g.add_edge("scenario_selection", "template")
    g.add_edge("template", END)
    return g.compile(checkpointer=checkpointer or InMemorySaver())
