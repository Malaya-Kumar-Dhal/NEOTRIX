"""Run and persist the complete local intelligence cycle."""
from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid4

from .council import verify_opportunities
from .dense_memory import DenseMemory
from .forge import construct_solutions
from .nexus import build_graph
from .oracle import forecast_signals
from .radar import detect_signals, match_cluster_lifecycle
from .stream_density import update_stream
from .synthesis import discover_opportunities
from .temporal_clusters import discover_clusters


def run_analysis(store, checkpoint: Callable[[str], None] | None = None) -> dict:
    checkpoint = checkpoint or (lambda _stage: None)
    checkpoint("loading")
    documents = store.list_documents(limit=10000)
    checkpoint("embedding")
    memory = DenseMemory(store)
    try:
        vector_status = memory.index(documents)
    finally:
        memory.close()
    previous = store.list_artifacts('signals')
    old_signals = previous[0]['payload'].get('items', []) if previous else []
    checkpoint("clustering")
    previous_clusters = store.list_artifacts('clusters', 1)
    clusters = discover_clusters(documents, previous_clusters[0]['payload']['items'] if previous_clusters else [])
    previous_stream = store.list_artifacts('stream_clusters', 1)
    stream = update_stream(documents, previous_stream[0]['payload']['state'] if previous_stream else None)
    signals = match_cluster_lifecycle(old_signals, detect_signals(documents) + stream['clusters'])
    checkpoint("graph")
    graph = build_graph(documents)
    checkpoint("forecasting")
    forecasts = forecast_signals(signals)
    checkpoint("opportunities")
    opportunities = verify_opportunities(discover_opportunities(signals, graph), documents)
    checkpoint("proposals")
    solutions = construct_solutions(opportunities)
    # Specifications are reviewable proposals. Execution requires an explicit
    # approval through the FORGE API, recorded separately in the audit trail.
    run_id = str(uuid4())
    timestamp = datetime.now(UTC).isoformat()
    for kind, items in [('signals', signals), ('clusters', clusters), ('graph', graph), ('forecasts', forecasts),
                        ('opportunities', opportunities), ('solutions', solutions)]:
        checkpoint(f"persisting_{kind}")
        store.add_artifact(kind, {'run_id': run_id, 'created_at': timestamp, 'items': items})
    store.add_artifact('stream_clusters', {'run_id': run_id, 'created_at': timestamp,
                                           'items': stream['clusters'], 'state': stream['state'],
                                           'indexed_new': stream['indexed_new'],
                                           'dropped_due_to_capacity': stream['dropped_due_to_capacity']})
    summary = {'id': run_id, 'created_at': timestamp, 'documents': len(documents),
               'vectors_indexed': vector_status['indexed'], 'vectors_available': vector_status['available'],
               'signals': len(signals), 'clusters': len(clusters), 'nodes': len(graph['nodes']), 'edges': len(graph['edges']),
               'stream_clusters': len(stream['clusters']), 'stream_documents_indexed': stream['indexed_new'],
               'stream_documents_dropped': stream['dropped_due_to_capacity'],
               'forecasts': len(forecasts), 'opportunities': len(opportunities), 'solutions': 0,
               'solution_proposals': len(solutions),
               'analysis_limit': 10000, 'truncated': store.count_documents() > len(documents)}
    store.add_artifact('runs', summary)
    store.audit('analysis_completed', summary)
    return summary
