"""Evidence-backed temporal relationship graph."""
from __future__ import annotations

import re
from collections import Counter
from hashlib import sha256
from itertools import combinations

import networkx as nx


def _entities(document: dict) -> set[str]:
    text = (document.get('title') or '') + ' ' + (document.get('text') or '')[:1500]
    named = {x.strip() for x in re.findall(r'\b(?:[A-Z][a-z]+|[A-Z]{2,})(?:\s+(?:[A-Z][a-z]+|[A-Z]{2,})){0,2}\b', text)}
    expanded = named | {part for name in named for part in name.split()}
    return {x for x in expanded if len(x) > 2 and x.lower() not in {'the', 'this', 'that', 'and', 'for', 'research'}}


def build_graph(documents: list[dict], *, max_nodes: int = 200) -> dict:
    counts = Counter(entity for doc in documents for entity in _entities(doc))
    names = {name for name, _ in counts.most_common(max_nodes)}
    nodes = [{'id': 'ent_' + sha256(name.lower().encode()).hexdigest()[:12], 'label': name,
              'type': 'entity', 'count': count,
              'evidence_ids': sorted({d['id'] for d in documents if d.get('id') and name in _entities(d)})}
             for name, count in counts.most_common(max_nodes)]
    ids = {node['label']: node['id'] for node in nodes}
    links: dict[tuple[str, str], dict] = {}
    for doc in documents:
        date = doc.get('observed_at') or doc.get('ingested_at')
        found = sorted(_entities(doc) & names)
        for a, b in combinations(found[:20], 2):
            key = ids[a], ids[b]
            edge = links.setdefault(key, {'source': key[0], 'target': key[1], 'type': 'co_occurs_with',
                                          'observed': True, 'evidence_ids': [], 'first_observed': date,
                                          'last_observed': date})
            if doc.get('id'):
                edge['evidence_ids'].append(doc['id'])
            if date:
                edge['first_observed'] = min(filter(None, [edge['first_observed'], date]))
                edge['last_observed'] = max(filter(None, [edge['last_observed'], date]))
    edges = []
    for edge in links.values():
        edge['evidence_ids'] = sorted(set(edge['evidence_ids']))
        edge['confidence'] = round(1 - .5 ** len(edge['evidence_ids']), 4)
        edges.append(edge)
    degree = Counter()
    for edge in edges:
        degree[edge['source']] += 1
        degree[edge['target']] += 1
    for node in nodes:
        node['degree'] = degree[node['id']]
    graph = nx.Graph()
    graph.add_nodes_from(node['id'] for node in nodes)
    graph.add_weighted_edges_from((e['source'], e['target'], e['confidence']) for e in edges)
    pagerank = nx.pagerank(graph, weight='weight') if graph.number_of_nodes() else {}
    betweenness = nx.betweenness_centrality(graph, weight=None) if graph.number_of_nodes() else {}
    communities = list(nx.community.greedy_modularity_communities(graph, weight='weight')) if graph.number_of_edges() else []
    community_ids = {node_id: i for i, group in enumerate(communities) for node_id in group}
    for node in nodes:
        node['pagerank'] = round(pagerank.get(node['id'], 0), 6)
        node['betweenness'] = round(betweenness.get(node['id'], 0), 6)
        node['community'] = community_ids.get(node['id'])
    candidates = []
    for a, b in nx.non_edges(graph):
        shared = sorted(set(graph.neighbors(a)) & set(graph.neighbors(b)))
        if len(shared) >= 2:
            candidates.append({'source': a, 'target': b, 'type': 'potentially_related',
                               'observed': False, 'confidence': round(min(.8, len(shared) / (len(shared) + 2)), 4),
                               'supporting_node_ids': shared, 'evidence_ids': [],
                               'method': 'common-neighbor link prediction'})
    candidates.sort(key=lambda item: (-item['confidence'], item['source'], item['target']))
    return {'nodes': nodes, 'edges': edges, 'method': 'named entity co-occurrence',
            'candidate_links': candidates[:100], 'community_count': len(communities),
            'limitations': 'Co-occurrence is observed; candidate links are inferred; causation is not established.'}
