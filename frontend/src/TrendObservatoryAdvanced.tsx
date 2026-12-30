import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import LineChartView from './LineChart'
import { list, type Item } from './api'
import StructuredResult from './StructuredResult'

export default function TrendObservatoryAdvanced(){
  const staticClusters=useQuery({queryKey:['clusters'],queryFn:()=>list('/clusters')})
  const streamClusters=useQuery({queryKey:['stream-clusters'],queryFn:()=>list('/stream/clusters')})
  const [selected,setSelected]=useState<Item|null>(null)
  const clusters=[...(staticClusters.data??[]),...(streamClusters.data??[])]
  const counts=selected?.monthly_counts as Record<string,number>|undefined
  const volume=selected?.monthly_source_volume as Record<string,number>|undefined
  const periods=Object.keys(volume??counts??{}).sort()
  const chart={tooltip:{trigger:'axis'},xAxis:{type:'category',data:periods},yAxis:{type:'value',min:0},
    series:[{type:'line',name:'Source-normalized activity',data:periods.map(p=>(counts?.[p]??0)/Math.max(1,volume?.[p]??1))}]}
  return <section className="collection"><header className="section-header"><div><span className="eyebrow">RADAR / TEMPORAL CLUSTERS</span><h1>Trend observatory</h1><p>Compare static HDBSCAN topics and incremental semantic microclusters.</p></div><span className="count-pill">{clusters.length} clusters</span></header>
    {(staticClusters.error||streamClusters.error)&&<p role="alert" className="work-error">{String(staticClusters.error||streamClusters.error)}</p>}
    {(staticClusters.isLoading||streamClusters.isLoading)&&<p role="status" className="work-empty">Loading temporal clusters…</p>}
    {!clusters.length&&<p className="work-empty">No clusters yet. Ingest dated evidence and run analysis.</p>}
    {clusters.map(c=><button className="work-row work-click" key={String(c.id)} onClick={()=>setSelected(c)}><span><strong>{String(c.label)}</strong><small>{String(c.lifecycle)} · {Array.isArray(c.evidence_ids)?c.evidence_ids.length:0} records · {String(c.source_diversity)} sources</small></span><b>{String(c.score)}</b></button>)}
    {selected&&<><h2>{String(selected.label)} activity</h2><LineChartView option={chart} height={260}/><p className="work-empty">Method: {String(selected.method??'Unavailable')} · Semantic drift: {String(selected.semantic_drift??'unavailable')} · Cross-domain convergence: {selected.cross_domain_convergence?'observed':'not established'}</p><StructuredResult data={selected} title="Trend details"/></>}
  </section>
}
