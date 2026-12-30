import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { label, list, request, type Item } from './api'
import StructuredResult from './StructuredResult'

type Finding={role:string;operation:string;result:Item;evidence_ids:string[];completed_at:string}
type Investigation={thread_id:string;mode:string;status:string;findings:Finding[];review_rounds:number;opportunity_id?:string}

export default function CouncilAdvanced(){
  const qc=useQueryClient();const [selected,setSelected]=useState<Investigation|null>(null),[reviews,setReviews]=useState(1)
  const opportunities=useQuery({queryKey:['opportunities'],queryFn:()=>list('/opportunities')})
  const history=useQuery({queryKey:['council-history'],queryFn:()=>request('/council/investigations') as Promise<Investigation[]>})
  const investigation=useMutation({mutationFn:(id:string)=>request(`/council/investigate/${id}?max_reviews=${reviews}`,{method:'POST'}) as Promise<Investigation>,onSuccess:r=>{setSelected(r);void qc.invalidateQueries({queryKey:['council-history']})}})
  return <section className="collection"><header className="section-header"><div><span className="eyebrow">COUNCIL / INVESTIGATIONS</span><h1>AI council</h1><p>Ten specialists inspect evidence, challenge hypotheses, and record bounded conclusions.</p></div></header>
    <div className="work-controls"><label>Maximum review rounds<select aria-label="Review rounds" value={reviews} onChange={e=>setReviews(Number(e.target.value))}><option value={1}>1</option><option value={2}>2</option></select></label></div>
    {(investigation.error||opportunities.error)&&<p role="alert" className="work-error">{String(investigation.error||opportunities.error)}</p>}
    {opportunities.isLoading?<p role="status" className="work-empty">Loading opportunities…</p>:opportunities.data?.length?opportunities.data.map(o=><div className="work-row" key={String(o.id)}><span><strong>{label(o)}</strong><small>{String(o.status)} · {Array.isArray(o.evidence_ids)?o.evidence_ids.length:0} cited records</small></span><button className="button secondary" onClick={()=>investigation.mutate(String(o.id))} disabled={investigation.isPending}>Investigate</button></div>):<p className="work-empty">No supported opportunities are available to investigate.</p>}
    {investigation.isPending&&<p role="status" className="work-empty">Council investigation running…</p>}
    <h2>Investigation history</h2>{history.isLoading?<p role="status" className="work-empty">Loading investigation history…</p>:history.data?.length?history.data.map(item=><button className="work-row work-click" key={item.thread_id} onClick={()=>setSelected(item)}><span><strong>{item.opportunity_id}</strong><small>{item.mode} · {item.status}</small></span><small>{item.findings.length} tool records</small></button>):<p className="work-empty">No investigations have been recorded.</p>}
    {selected&&<><h2>Conclusion</h2><p className="work-empty">{selected.status} · {selected.mode} mode · {selected.review_rounds} review round(s)</p><div className="graph-explorer-grid">{selected.findings.map((f,i)=><details className="work-row" key={`${f.role}-${i}`}><summary><strong>{f.role}</strong> · {f.operation}</summary><p>Evidence: {f.evidence_ids.join(', ')||'No cited records'}</p><StructuredResult data={f.result} title={`${f.role} finding`}/></details>)}</div></>}
  </section>
}
