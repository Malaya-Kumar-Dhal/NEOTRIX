from neotrix.council import verify_opportunities
from neotrix.forge import construct_solutions, execute_solution
from neotrix.nexus import build_graph
from neotrix.oracle import forecast_signals
from neotrix.radar import detect_signals, match_cluster_lifecycle
from neotrix.synthesis import discover_opportunities


def docs():
    return [
        {'id': '1', 'source': 'alpha', 'title': 'Quantum Sensor', 'text': 'Quantum sensor research', 'published_at': '2025-01-01T00:00:00Z'},
        {'id': '2', 'source': 'beta', 'title': 'Quantum Sensor', 'text': 'Quantum sensor launch', 'published_at': '2025-02-01T00:00:00Z'},
        {'id': '3', 'source': 'alpha', 'title': 'Solar Storage', 'text': 'Solar storage research', 'published_at': '2025-01-01T00:00:00Z'},
        {'id': '4', 'source': 'beta', 'title': 'Solar Storage', 'text': 'Solar storage launch', 'published_at': '2025-02-01T00:00:00Z'},
    ]


def test_signal_forecast_and_evidence():
    signals = detect_signals(docs())
    assert signals and all(s['evidence_ids'] for s in signals)
    assert all(s['monthly_source_volume']['2025-01'] == 2 for s in signals)
    forecasts = forecast_signals(signals)
    assert forecasts and all(p['lower'] <= p['estimate'] <= p['upper'] for f in forecasts for p in f['forecast'])
    assert all(s['lifecycle'] == 'birth' for s in match_cluster_lifecycle([], signals))


def test_graph_and_review():
    graph = build_graph(docs())
    assert graph['nodes'] and graph['edges']
    assert all(node['evidence_ids'] for node in graph['nodes'])
    assert all(e['observed'] and e['evidence_ids'] for e in graph['edges'])
    assert all(0 <= node['pagerank'] <= 1 and 0 <= node['betweenness'] <= 1 for node in graph['nodes'])
    assert graph['community_count'] >= 1
    opportunities = discover_opportunities(detect_signals(docs()), graph)
    assert all(o['evidence_ids'] for o in opportunities)
    assert all(o['reviews'] for o in verify_opportunities(opportunities, docs()))


def test_inferred_links_are_separate_from_observations():
    records = [
        {'id': 'a', 'title': 'Alpha Center', 'text': 'Alpha Center'},
        {'id': 'b', 'title': 'Beta Center', 'text': 'Beta Center'},
        {'id': 'c', 'title': 'Alpha Network', 'text': 'Alpha Network'},
        {'id': 'd', 'title': 'Beta Network', 'text': 'Beta Network'},
    ]
    graph = build_graph(records)
    assert all(not link['observed'] and not link['evidence_ids'] for link in graph['candidate_links'])


def test_dormant_signal_revives():
    old = [{'id': 'signal', 'lifecycle': 'dormant', 'evidence_ids': ['a']}]
    current = [{'id': 'signal', 'evidence_ids': ['a', 'b']}]
    assert match_cluster_lifecycle(old, current)[0]['lifecycle'] == 'revival'


def test_executable_solution():
    opportunity = {'id': 'opp_test', 'label': 'quantum with solar', 'status': 'supported',
                   'evidence_ids': ['1', '2', '3', '4'], 'signal_ids': ['sig_a', 'sig_b']}
    solution = construct_solutions([opportunity])[0]
    report = execute_solution(solution, docs())
    assert report['status'] == 'executed'
    assert report['source_volume'] == {'2025-01': 2, '2025-02': 2}
    assert report['counts'][0] == {'2025-01': 1, '2025-02': 1}
    assert set(report['evidence_ids']) == {'1', '2', '3', '4'}


def test_calendar_gaps_are_not_collapsed():
    signal = {'id': 'gap', 'label': 'quantum', 'monthly_counts': {'2025-01': 2, '2025-03': 1},
              'monthly_source_volume': {'2025-01': 3, '2025-02': 4, '2025-03': 3}}
    forecast = forecast_signals([signal])[0]
    assert forecast['forecast'][0]['period'] == '2025-04'
    solution = construct_solutions([{'id': 'gap', 'label': 'quantum with solar', 'status': 'supported',
                                     'evidence_ids': ['1', '2'], 'signal_ids': ['a', 'b']}])[0]
    sparse = [dict(docs()[0], published_at='2025-01-01'), dict(docs()[2], published_at='2025-03-01')]
    report = execute_solution(solution, sparse)
    assert report['periods'] == ['2025-01', '2025-02', '2025-03']
