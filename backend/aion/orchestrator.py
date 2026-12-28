"""Run and persist the complete local intelligence cycle."""
from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from .council import verify_opportunities
from .forge import construct_solutions, execute_solution
from .nexus import build_graph
from .oracle import forecast_signals
from .radar import detect_signals, match_cluster_lifecycle
from .synthesis import discover_opportunities


def run_analysis(store) -> dict:
    documents = store.list_documents(limit=10000)
    previous = store.list_artifacts('signals')
    old_signals = previous[0]['payload'].get('items', []) if previous else []
    signals = match_cluster_lifecycle(old_signals, detect_signals(documents))
    graph = build_graph(documents)
    forecasts = forecast_signals(signals)
    opportunities = verify_opportunities(discover_opportunities(signals, graph), documents)
    solutions = construct_solutions(opportunities)
    for solution in solutions:
        solution['execution'] = execute_solution(solution, documents)
        solution['status'] = 'executed'
    run_id = str(uuid4())
    timestamp = datetime.now(UTC).isoformat()
    for kind, items in [('signals', signals), ('graph', graph), ('forecasts', forecasts),
                        ('opportunities', opportunities), ('solutions', solutions)]:
        store.add_artifact(kind, {'run_id': run_id, 'created_at': timestamp, 'items': items})
    summary = {'id': run_id, 'created_at': timestamp, 'documents': len(documents),
               'signals': len(signals), 'nodes': len(graph['nodes']), 'edges': len(graph['edges']),
               'forecasts': len(forecasts), 'opportunities': len(opportunities), 'solutions': len(solutions),
               'analysis_limit': 10000, 'truncated': store.count_documents() > len(documents)}
    store.add_artifact('runs', summary)
    store.audit('analysis_completed', summary)
    return summary
