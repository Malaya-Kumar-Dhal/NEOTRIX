"""Bounded LangGraph investigation with ten evidence-visible specialist operations."""
from __future__ import annotations

import os
import sqlite3
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from .nexus import build_graph
from .oracle import forecast_signals
from .radar import detect_signals


class CouncilState(TypedDict, total=False):
    opportunity: dict
    documents: list[dict]
    findings: list[dict]
    status: str
    mode: str


class StrategicHypothesis(BaseModel):
    hypothesis: str = Field(max_length=500)
    alternative_explanation: str = Field(max_length=500)
    validation_test: str = Field(max_length=500)


def _finding(role: str, operation: str, result: dict, evidence_ids: list[str]) -> dict:
    return {"role": role, "operation": operation, "result": result,
            "evidence_ids": evidence_ids, "completed_at": datetime.now(UTC).isoformat()}


def _append(state: CouncilState, role: str, operation: str, result: dict,
            evidence_ids: list[str] | None = None) -> CouncilState:
    return {"findings": state.get("findings", []) + [_finding(role, operation, result,
              evidence_ids if evidence_ids is not None else state["opportunity"].get("evidence_ids", []))]}


def observer(state: CouncilState) -> CouncilState:
    cited = set(state["opportunity"].get("evidence_ids", []))
    found = [d for d in state["documents"] if d["id"] in cited]
    return _append(state, "Observer", "retrieve_cited_documents",
                   {"cited": len(cited), "found": len(found)}, [d["id"] for d in found])


def historian(state: CouncilState) -> CouncilState:
    cited = set(state["opportunity"].get("evidence_ids", []))
    docs = [d for d in state["documents"] if d["id"] in cited]
    dates = sorted(d["published_at"] for d in docs if d.get("published_at"))
    return _append(state, "Historian", "inspect_publication_timeline",
                   {"earliest": dates[0] if dates else None, "latest": dates[-1] if dates else None,
                    "dated_records": len(dates)})


def pattern_analyst(state: CouncilState) -> CouncilState:
    signals = detect_signals(state["documents"])
    relevant = [s for s in signals if s["id"] in state["opportunity"].get("signal_ids", [])]
    return _append(state, "Pattern Analyst", "compute_signal_cohorts",
                   {"signals": [{"id": s["id"], "score": s["score"], "growth": s["growth"]} for s in relevant]})


def graph_analyst(state: CouncilState) -> CouncilState:
    graph = build_graph(state["documents"])
    return _append(state, "Graph Analyst", "compute_evidence_graph",
                   {"nodes": len(graph["nodes"]), "observed_edges": len(graph["edges"]),
                    "inferred_links": len(graph["candidate_links"])})


def forecaster(state: CouncilState) -> CouncilState:
    signals = detect_signals(state["documents"])
    relevant = [s for s in signals if s["id"] in state["opportunity"].get("signal_ids", [])]
    forecasts = forecast_signals(relevant)
    return _append(state, "Forecaster", "forecast_relevant_activity",
                   {"forecasts": [{"signal_id": f["signal_id"], "points": f["forecast"]} for f in forecasts]})


def strategist(state: CouncilState) -> CouncilState:
    opportunity = state["opportunity"]
    if os.getenv("GROQ_API_KEY"):
        from langchain_groq import ChatGroq

        model = ChatGroq(model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"), temperature=0)
        structured = model.with_structured_output(StrategicHypothesis)
        response = structured.invoke("Use only the following cited opportunity. Give a tentative hypothesis, "
                                     "alternative explanation, and measurable validation test. "
                                     f"Opportunity: {opportunity.get('hypothesis')}. "
                                     f"Evidence IDs: {opportunity.get('evidence_ids')}.")
        return {**_append(state, "Strategist", "groq_structured_hypothesis", response.model_dump()),
                "mode": "groq"}
    return {**_append(state, "Strategist", "retain_computed_hypothesis",
                      {"hypothesis": opportunity.get("hypothesis"), "validation_test": opportunity.get("test")}),
            "mode": "deterministic"}


def skeptic(state: CouncilState) -> CouncilState:
    cited = set(state["opportunity"].get("evidence_ids", []))
    sources = {d["source"] for d in state["documents"] if d["id"] in cited}
    return _append(state, "Skeptic", "test_independent_corroboration",
                   {"distinct_sources": len(sources), "alternative": "Shared publication or source bias may explain co-emergence"})


def evidence_auditor(state: CouncilState) -> CouncilState:
    cited = set(state["opportunity"].get("evidence_ids", []))
    available = {d["id"] for d in state["documents"]}
    return _append(state, "Evidence Auditor", "resolve_every_citation",
                   {"missing_ids": sorted(cited - available), "grounded": bool(cited) and cited <= available})


def solution_architect(state: CouncilState) -> CouncilState:
    return _append(state, "Solution Architect", "define_validation_inputs",
                   {"required_inputs": ["dated documents", "source identifiers"],
                    "operation": "lead-lag comparison with source-volume normalization"})


def validator(state: CouncilState) -> CouncilState:
    checks = {f["role"]: f for f in state["findings"]}
    grounded = checks["Evidence Auditor"]["result"]["grounded"]
    corroborated = checks["Skeptic"]["result"]["distinct_sources"] >= 2
    status = "supported" if grounded and corroborated else "needs_validation"
    return {**_append(state, "Validator", "calibrate_conclusion",
                      {"grounded": grounded, "corroborated": corroborated, "status": status}), "status": status}


def investigate(opportunity: dict, documents: list[dict], checkpoint_path: str | Path,
                thread_id: str) -> dict:
    flow = StateGraph(CouncilState)
    roles = [observer, historian, pattern_analyst, graph_analyst, forecaster,
             strategist, skeptic, evidence_auditor, solution_architect, validator]
    for role in roles:
        flow.add_node(role.__name__, role)
    flow.add_edge(START, roles[0].__name__)
    for before, after in pairwise(roles):
        flow.add_edge(before.__name__, after.__name__)
    flow.add_edge(roles[-1].__name__, END)
    path = Path(checkpoint_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path, check_same_thread=False) as connection:
        app = flow.compile(checkpointer=SqliteSaver(connection))
        result = app.invoke({"opportunity": opportunity, "documents": documents, "findings": []},
                            config={"configurable": {"thread_id": thread_id}},
                            recursion_limit=20)
    return {"thread_id": thread_id, "mode": result["mode"], "status": result["status"],
            "findings": result["findings"]}
