import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { request, type Item } from './api'

type Graph = {nodes:{id:string;label:string;count:number}[];edges:{source:string;target:string;confidence:number;evidence_ids:string[]}[]}
type Search = {evidence:{document:Item;score:number;provenance:Item}[];paths:{labels:string[];score:number;evidence_ids:string[]}[];agreements:Item[]}

export default function GraphExplorer(){
  const [asOf,setAsOf]=useState(''),[nodeId,setNodeId]=useState(''),[question,setQuestion]=useState('')
  const [result,setResult]=useState<Search|null>(null),[error,setError]=useState('')
  const cutoff=asOf?`&as_of=${encodeURIComponent(new Date(asOf).toISOString())}`:''
  const graph=useQuery({queryKey:['graphrag-explore',asOf,nodeId],queryFn:()=>request(`/graphrag/explore?limit=100${cutoff}${nodeId?`&node_id=${encodeURIComponent(nodeId)}`:''}`) as Promise<Graph>})
  const timeline=useQuery({queryKey:['entity-timeline',nodeId,asOf],enabled:!!nodeId,queryFn:()=>request(`/graph/entities/${encodeURIComponent(nodeId)}/timeline${asOf?`?as_of=${encodeURIComponent(new Date(asOf).toISOString())}`:''}`) as Promise<{entity:Item;events:Item[]}>})
  const search=async()=>{setError('');try{setResult(await request(`/graphrag/search?q=${encodeURIComponent(question)}${cutoff}`) as Search)}catch(e){setError(String(e))}}
  const shown=graph.data?.nodes.slice(0,50)??[]
  const positions=new Map(shown.map((n,i)=>{const angle=i*2.399963;const radius=30+Math.sqrt(i)*38;return [n.id,{x:400+Math.cos(angle)*radius,y:300+Math.sin(angle)*radius}]}))
  return <section className="collection"><header className="section-header"><div><span className="eyebrow">NEXUS / TEMPORAL GRAPHRAG</span><h1>Knowledge graph</h1><p>Explore observed links and source-backed multi-hop evidence at a historical cutoff.</p></div></header>
    <div className="work-controls"><input aria-label="Graph historical cutoff" type="datetime-local" value={asOf} onChange={e=>{setAsOf(e.target.value);setNodeId('');setResult(null)}}/><input aria-label="Graph question" placeholder="Ask about a relationship" value={question} onChange={e=>setQuestion(e.target.value)}/><button className="button primary" disabled={!question} onClick={()=>void search()}>Retrieve evidence</button>{nodeId&&<button className="button secondary" onClick={()=>setNodeId('')}>Show all nodes</button>}</div>
    {(graph.error||error)&&<p role="alert" className="work-error">{String(graph.error||error)}</p>}
    <p className="work-empty">{graph.data?.nodes.length??0} entities · {graph.data?.edges.length??0} observed links. Select an entity to traverse its neighborhood.</p>
    <div className="graph-frame">{shown.length?<svg viewBox="0 0 800 600" role="img" aria-label="Knowledge graph">{graph.data?.edges.map((e,i)=>{const a=positions.get(e.source),b=positions.get(e.target);return a&&b?<line key={i} x1={a.x} y1={a.y} x2={b.x} y2={b.y} className="observed-edge" opacity="0.65"/>:null})}{shown.map(n=>{const p=positions.get(n.id)!;return <g key={n.id} className="graph-node" onClick={()=>setNodeId(n.id)}><circle cx={p.x} cy={p.y} r={nodeId===n.id?13:9} fill="#d8ad6b" stroke="#102535" strokeWidth="3"/><text x={p.x+15} y={p.y+4}>{n.label.slice(0,24)}</text></g>})}</svg>:<p className="work-empty">No entities at this cutoff.</p>}</div>
    <div className="graph-explorer-grid"><div><h2>Entities</h2>{graph.data?.nodes.map(n=><button className="work-row work-click" key={n.id} onClick={()=>setNodeId(n.id)}><strong>{n.label}</strong><small>{n.count} records</small></button>)}</div><div><h2>Relationships</h2>{graph.data?.edges.slice(0,50).map((e,i)=><div className="work-row" key={i}><span><strong>{graph.data?.nodes.find(n=>n.id===e.source)?.label} ↔ {graph.data?.nodes.find(n=>n.id===e.target)?.label}</strong><small>{e.evidence_ids.length} records · confidence {e.confidence}</small></span></div>)}</div></div>
    {nodeId&&<><h2>Entity timeline</h2>{timeline.error&&<p role="alert" className="work-error">{String(timeline.error)}</p>}{timeline.data?.events.map(event=><div className="work-row" key={String(event.document_id)}><span><strong>{String(event.title)}</strong><small>{String(event.published_at??event.observed_at)} · {String(event.source)} · evidence {String(event.document_id)}</small></span></div>)}</>}
    {result&&<><h2>Ranked evidence</h2>{result.evidence.map(e=><details className="work-row" key={String(e.document.id)}><summary>{String(e.document.title)} · {e.score.toFixed(3)} · {String(e.document.source)}</summary><pre className="work-result">{JSON.stringify(e.provenance,null,2)}</pre><p>{String(e.document.text).slice(0,1000)}</p></details>)}<h2>Multi-hop paths</h2>{result.paths.map((p,i)=><details className="work-row" key={i}><summary>{p.labels.join(' → ')} · {p.score.toFixed(3)}</summary><p>Evidence IDs: {p.evidence_ids.join(', ')}</p></details>)}<h2>Evidence agreement checks</h2><pre className="work-result">{JSON.stringify(result.agreements,null,2)}</pre></>}
  </section>
}
