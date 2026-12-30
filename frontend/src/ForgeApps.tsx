import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { approveSolution, label, list, request, type Item } from './api'
import StructuredResult from './StructuredResult'

type Node = {id:string;op:string;depends_on:string[];config:Item}
type App = Item & {id:string;status:string;version:number;spec:{title:string;nodes:Node[];input_columns:string[]}}
type Run = Item & {id:string;output:{nodes:{id:string;op:string;runtime_ms:number;result:Item}[];table:Item[];runtime_ms:number}}
const json=(v:unknown)=>JSON.stringify(v,null,2)

function Dag({nodes}:{nodes:Node[]}){return <div className="forge-dag" aria-label="Workflow graph">{nodes.map((node,i)=><div className="forge-dag-node" key={node.id}><small>{String(i+1).padStart(2,'0')}</small><strong>{node.op}</strong><span>{node.id}</span><em>{node.depends_on.length?`← ${node.depends_on.join(', ')}`:'input'}</em></div>)}</div>}

export function ForgeStudioAdvanced(){
  const qc=useQueryClient();const opportunities=useQuery({queryKey:['opportunities'],queryFn:()=>list('/opportunities')});
  const apps=useQuery({queryKey:['forge-apps'],queryFn:()=>request('/forge/apps') as Promise<App[]>});
  const [opportunityId,setOpportunityId]=useState(''),[selectedId,setSelectedId]=useState(''),[error,setError]=useState('');
  const [generatedApp,setGeneratedApp]=useState<App|null>(null);
  const [rows,setRows]=useState(json(Array.from({length:12},(_,i)=>({month:i+1,count:2+i%3+Math.floor(i/4)}))));
  const [specText,setSpecText]=useState('');const [run,setRun]=useState<Run|null>(null);
  const selected=apps.data?.find(a=>a.id===selectedId)??(generatedApp?.id===selectedId?generatedApp:null);
  const history=useQuery({queryKey:['forge-history',selectedId],queryFn:()=>request(`/forge/apps/${selectedId}/history`) as Promise<Run[]>,enabled:!!selectedId});
  const versions=useQuery({queryKey:['forge-versions',selectedId],queryFn:()=>request(`/forge/apps/${selectedId}/versions`) as Promise<App[]>,enabled:!!selectedId});
  const act=useMutation({mutationFn:async(action:'generate'|'approve'|'execute'|'version')=>{
    const parsed=JSON.parse(rows) as Item[];
    if(action==='generate'){
      const opportunity=opportunities.data?.find(o=>String(o.id)===opportunityId)??{title:'Trend forecast',hypothesis:'Forecast future demand'};
      return request('/forge/apps/generate',{method:'POST',headers:{'Content-Type':'application/json'},body:json({opportunity,rows:parsed})}) as Promise<Item>;
    }
    if(!selected)throw Error('Select an application');
    return request(`/forge/apps/${selected.id}/${action==='version'?'versions':action}`,{method:'POST',headers:{'Content-Type':'application/json'},body:action==='version'?specText:rows}) as Promise<Item>;
  },onSuccess:(data,action)=>{
    setError('')
    if(action==='generate'||action==='version'){
      const created=data as App
      setGeneratedApp(created);setSelectedId(created.id);setSpecText(json(created.spec))
      qc.setQueryData<App[]>(['forge-apps'],old=>[...(old??[]).filter(app=>app.id!==created.id),created])
    }else{
      setRun(data as Run)
      if(action==='approve'&&selected){
        const approved={...selected,status:'approved'}
        setGeneratedApp(approved)
        qc.setQueryData<App[]>(['forge-apps'],old=>(old??[]).map(app=>app.id===approved.id?approved:app))
      }
    }
    void qc.invalidateQueries({queryKey:['forge-apps']});void qc.invalidateQueries({queryKey:['forge-history']});void qc.invalidateQueries({queryKey:['forge-versions']})
  },onError:e=>setError(String(e))});
  const exportApp=async(format="package")=>{if(!selected)return;try{const result=await request(format==="package"?`/forge/apps/${selected.id}/export`:`/forge/apps/${selected.id}/report/${format}`) as {filename:string;base64:string;content_type:string};const bytes=Uint8Array.from(atob(result.base64),c=>c.charCodeAt(0));const url=URL.createObjectURL(new Blob([bytes],{type:result.content_type}));const anchor=document.createElement('a');anchor.href=url;anchor.download=result.filename;anchor.click();URL.revokeObjectURL(url)}catch(e){setError(String(e))}};
  return <section className="collection"><header className="section-header"><div><span className="eyebrow">FORGE / COMPOSITIONAL APPLICATIONS</span><h1>FORGE studio</h1><p>Inspect evidence, generate a bounded workflow, approve construction, and run it with new data.</p></div></header>
    <h2>Opportunity evidence</h2><div className="work-controls"><select aria-label="Opportunity" value={opportunityId} onChange={e=>setOpportunityId(e.target.value)}><option value="">Example forecasting objective</option>{opportunities.data?.map(o=><option key={String(o.id)} value={String(o.id)}>{label(o)}</option>)}</select></div>{opportunityId&&<StructuredResult data={opportunities.data?.find(o=>String(o.id)===opportunityId)} title="Opportunity evidence"/>}
    <h2>Input configuration</h2><textarea className="forge-input" aria-label="Application input rows" value={rows} onChange={e=>setRows(e.target.value)}/><div className="work-controls"><button className="button primary" onClick={()=>act.mutate('generate')} disabled={act.isPending}>Generate workflow</button><select aria-label="Generated application" value={selectedId} onChange={e=>{setSelectedId(e.target.value);const app=apps.data?.find(a=>a.id===e.target.value);setSpecText(app?json(app.spec):'');setRun(null)}}><option value="">Select application</option>{apps.data?.map(a=><option key={a.id} value={a.id}>{a.spec.title} · v{a.version} · {a.status}</option>)}</select></div>
    {(error||apps.error)&&<p role="alert" className="work-error">{String(error||apps.error)}</p>}{act.isPending&&<p role="status" className="work-empty">Constructing and evaluating workflow…</p>}
    {selected&&<><h2>Generated workflow · version {selected.version}</h2><p className="work-empty">Composition: {String(selected.composition_mode??'user supplied')} · Evidence: {Array.isArray(selected.evidence_ids)?selected.evidence_ids.length:0} records</p><Dag nodes={selected.spec.nodes}/><textarea className="forge-input" aria-label="Workflow specification" value={specText} onChange={e=>setSpecText(e.target.value)}/><div className="work-controls">{selected.status==='awaiting_approval'?<button className="button primary" onClick={()=>act.mutate('approve')} disabled={act.isPending}>Approve and construct</button>:<><button className="button primary" onClick={()=>act.mutate('execute')} disabled={act.isPending}>Run with new inputs</button><button className="button secondary" onClick={()=>act.mutate('version')} disabled={act.isPending}>Save new version for approval</button><button className="button secondary" onClick={()=>void exportApp()}>Export package</button><button className="button secondary" onClick={()=>void exportApp("csv")}>CSV report</button><button className="button secondary" onClick={()=>void exportApp("pdf")}>PDF report</button><button className="button secondary" onClick={()=>void exportApp("html")}>HTML artifact</button></>}</div></>}
    {run&&<><h2>Training and evaluation</h2><div className="forge-dag">{run.output.nodes.map(n=><div className="forge-dag-node" key={n.id}><strong>{n.op}</strong><span>{n.runtime_ms} ms</span><StructuredResult data={n.result} title={`${n.op} output`}/></div>)}</div><h2>Application preview</h2><StructuredResult data={run.output.table} title="Application output"/></>}
    {selected&&<><h2>Version history</h2>{versions.data?.map(item=><details className="work-row" key={item.version}><summary>Version {item.version} · {item.status}</summary><Dag nodes={item.spec.nodes}/></details>)}<h2>Execution history</h2>{history.data?.map(item=><button className="work-row work-click" key={item.id} onClick={()=>setRun(item)}><strong>{item.id}</strong><small>v{String(item.version)} · {String(item.output.runtime_ms)} ms</small></button>)}</>}
  </section>
}

export function SolutionLibraryAdvanced(){
  const qc=useQueryClient()
  const apps=useQuery({queryKey:['forge-apps'],queryFn:()=>request('/forge/apps') as Promise<App[]>})
  const builds=useQuery({queryKey:['forge-builds'],queryFn:()=>list('/forge/builds')})
  const proposals=useQuery({queryKey:['solutions'],queryFn:()=>list('/solutions')})
  const execute=useMutation({mutationFn:(id:string)=>approveSolution(id),onSuccess:()=>void qc.invalidateQueries()})
  return <section className="collection"><header className="section-header"><div><span className="eyebrow">FORGE / LIBRARY</span><h1>Solution library</h1><p>Generated evidence solutions, approved application versions, and reproducible analytical executions.</p></div></header>
    {(apps.error||builds.error||proposals.error||execute.error)&&<p role="alert" className="work-error">{String(apps.error||builds.error||proposals.error||execute.error)}</p>}
    <h2>Generated analysis solutions</h2>{proposals.isLoading?<p className="work-empty">Loading generated solutions…</p>:proposals.data?.length?<div className="structured-cards">{proposals.data.map(solution=>{const input=solution.input as Item|undefined;return <article className="structured-card" key={String(solution.id)}><header><strong>{String(solution.title??solution.id)}</strong><span className="score">{String(solution.status??'status unavailable')}</span></header><p>{String(solution.output??'Reproducible source-grounded analysis')}</p><small className="provenance-line">Opportunity {String(solution.opportunity_id??'unavailable')} · {Array.isArray(input?.document_ids)?(input.document_ids as unknown[]).length:0} evidence records</small>{Array.isArray(solution.steps)&&<ol>{(solution.steps as unknown[]).map((step,index)=><li key={index}>{String(step)}</li>)}</ol>}{solution.status==='specification_ready'&&<button className="button primary" onClick={()=>execute.mutate(String(solution.id))} disabled={execute.isPending}>{execute.isPending?'Executing…':'Approve and execute'}</button>}{Array.isArray(solution.builds)&&solution.builds.length>0&&<StructuredResult data={solution.builds} title="Execution history"/>}</article>})}</div>:<p className="work-empty">No evidence-backed solutions have been generated yet.</p>}
    <h2>Approved applications</h2>{apps.isLoading?<p className="work-empty">Loading approved applications…</p>:apps.data?.length?apps.data.map(a=><details className="work-row" key={a.id}><summary>{a.spec.title} · v{a.version} · {a.status}</summary><Dag nodes={a.spec.nodes}/><StructuredResult data={a.input_profile} title="Input profile"/></details>):<p className="work-empty">No approved applications yet.</p>}
    <h2>Earlier compositional builds</h2>{builds.data?.length?builds.data.map(b=><details className="work-row" key={String(b.id)}><summary>{label(b)}</summary><StructuredResult data={b} title="Build record"/></details>):<p className="work-empty">No compositional builds recorded.</p>}
  </section>
}
