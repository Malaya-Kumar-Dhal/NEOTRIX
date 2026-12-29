import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { label, list, request, type Item } from './api'

const json=(value:unknown)=>JSON.stringify(value,null,2)
function Shell({title,description,children}:{title:string;description:string;children:React.ReactNode}){return <section className="collection"><header className="section-header"><div><span className="eyebrow">AION / WORKSTATION</span><h1>{title}</h1><p>{description}</p></div></header>{children}</section>}
function Result({data}:{data:unknown}){return <pre className="work-result">{json(data)}</pre>}
function Status({error}:{error:unknown}){return error?<p role="alert" className="work-error">{String(error)}</p>:null}

export function DataSources(){
  const qc=useQueryClient();
  const datasets=useQuery({queryKey:['datasets'],queryFn:()=>list('/datasets')});
  const [preview,setPreview]=useState<Item|null>(null);
  const [datasetNotice,setDatasetNotice]=useState('');
  const [classification,setClassification]=useState<Item|null>(null);
  const sources=useQuery({queryKey:['sources'],queryFn:()=>list('/sources')});
  const [url,setUrl]=useState('');const [name,setName]=useState('');
  const [provider,setProvider]=useState('openalex');const [query,setQuery]=useState('');
  const add=useMutation({mutationFn:()=>request('/sources',{method:'POST',headers:{'Content-Type':'application/json'},body:json({url,name,interval_seconds:900})}),onSuccess:()=>void qc.invalidateQueries({queryKey:['sources']})});
  const remove=useMutation({mutationFn:(id:string)=>request(`/sources/${id}`,{method:'DELETE'}),onSuccess:()=>void qc.invalidateQueries({queryKey:['sources']})});
  const ingest=useMutation({mutationFn:()=>request(`/connectors/${provider}/ingest?q=${encodeURIComponent(query)}&limit=20`,{method:'POST'}),onSuccess:()=>void qc.invalidateQueries()});
  const deleteDataset=useMutation({mutationFn:(id:string)=>request(`/datasets/${id}?confirm=true`,{method:'DELETE'}),onSuccess:()=>{setPreview(null);void qc.invalidateQueries()}});
  const resetDataset=useMutation({mutationFn:(id:string)=>request(`/datasets/${id}/analysis`,{method:'DELETE'}),onSuccess:()=>void qc.invalidateQueries()});
  const analyzeDataset=useMutation({mutationFn:(id:string)=>request(`/jobs/analyze?dataset_id=${encodeURIComponent(id)}`,{method:'POST'}),onSuccess:()=>setDatasetNotice('Dataset analysis queued. Follow it in Engineering control.')});
  const classifyDataset=useMutation({mutationFn:(id:string)=>request(`/ai/classify/${encodeURIComponent(id)}`,{method:'POST'}) as Promise<Item>,onSuccess:r=>setClassification(r)});
  return <Shell title="Data sources" description="Register public feeds and search named research and technology connectors.">
    <h2>Uploaded datasets</h2><Status error={datasets.error||deleteDataset.error||resetDataset.error||analyzeDataset.error||classifyDataset.error}/>
    {datasets.data?.map(d=><div className="work-row" key={String(d.id)}><span><strong>{String(d.name)}</strong><small>{String(d.record_count)} records · {String(d.size_bytes)} bytes · {String(d.ingested_at)}</small></span><div className="work-controls"><button className="button secondary" onClick={async()=>{try{setPreview(await request(`/datasets/${d.id}?limit=20`) as Item)}catch(e){setDatasetNotice(String(e))}}}>Preview / schema</button><button className="button secondary" onClick={()=>classifyDataset.mutate(String(d.id))} disabled={classifyDataset.isPending}>{classifyDataset.isPending?'Classifying…':'Classify with Groq'}</button><button className="button secondary" onClick={()=>analyzeDataset.mutate(String(d.id))}>Analyze dataset</button><button className="button secondary" onClick={()=>resetDataset.mutate(String(d.id))}>Reset results</button><button className="button secondary" onClick={()=>{if(window.confirm(`Permanently delete ${String(d.name)} and its derived data?`))deleteDataset.mutate(String(d.id))}}>Delete dataset</button></div></div>)}
    {classification&&<><h3>Groq dataset understanding</h3><Result data={classification}/></>}
    {datasetNotice&&<p role="status" className="work-empty">{datasetNotice}</p>}{preview&&<><h3>Dataset preview and schema</h3><Result data={preview}/></>}
    <h2>Scheduled sources</h2><div className="work-controls"><input aria-label="Source name" placeholder="Source name" value={name} onChange={e=>setName(e.target.value)}/><input aria-label="Source URL" placeholder="https://example.org/feed.xml" value={url} onChange={e=>setUrl(e.target.value)}/><button className="button primary" onClick={()=>add.mutate()} disabled={!url||!name||add.isPending}>Register source</button></div>
    <Status error={add.error||remove.error||sources.error}/>{sources.data?.map(s=><div className="work-row" key={String(s.id)}><span><strong>{label(s)}</strong><small>{String(s.url)}</small></span><button className="button secondary" onClick={()=>remove.mutate(String(s.id))}>Remove</button></div>)}
    <h2>Public connectors</h2><div className="work-controls"><select aria-label="Connector" value={provider} onChange={e=>setProvider(e.target.value)}>{['openalex','arxiv','crossref','hackernews','github','gdelt'].map(x=><option key={x}>{x}</option>)}</select><input aria-label="Connector query" placeholder="Research topic" value={query} onChange={e=>setQuery(e.target.value)}/><button className="button primary" onClick={()=>ingest.mutate()} disabled={!query||ingest.isPending}>Ingest results</button></div><Status error={ingest.error}/>{Boolean(ingest.data)&&<Result data={ingest.data}/>}
  </Shell>
}

export function TemporalMemory(){const [query,setQuery]=useState('');const [asOf,setAsOf]=useState('');const [results,setResults]=useState<unknown>(null);const [error,setError]=useState('');const index=useMutation({mutationFn:()=>request('/memory/index',{method:'POST'})});const search=async()=>{setError('');try{setResults(await request(`/memory/search?q=${encodeURIComponent(query)}${asOf?`&as_of=${encodeURIComponent(new Date(asOf).toISOString())}`:''}`))}catch(e){setError(String(e))}};return <Shell title="Temporal memory" description="Build a persistent BGE vector index and search only evidence available at the selected time."><div className="work-controls"><button className="button primary" onClick={()=>index.mutate()} disabled={index.isPending}>{index.isPending?'Indexing…':'Index new evidence'}</button><input aria-label="Semantic query" placeholder="Semantic query" value={query} onChange={e=>setQuery(e.target.value)}/><input aria-label="Available as of" type="datetime-local" value={asOf} onChange={e=>setAsOf(e.target.value)}/><button className="button secondary" onClick={()=>void search()} disabled={!query}>Search</button></div><Status error={index.error||error}/>{Boolean(index.data)&&<Result data={index.data}/ >}{Boolean(results)&&<Result data={results}/>}</Shell>}

export function TrendObservatory(){const clusters=useQuery({queryKey:['clusters'],queryFn:()=>list('/clusters')});const [selected,setSelected]=useState<Item|null>(null);return <Shell title="Trend observatory" description="BGE/HDBSCAN topic clusters with volume-normalized histories and lifecycle continuity."><Status error={clusters.error}/>{clusters.data?.length?clusters.data.map(c=><button className="work-row work-click" key={String(c.id)} onClick={()=>setSelected(c)}><span><strong>{label(c)}</strong><small>{String(c.lifecycle)} · {String(c.evidence_ids instanceof Array?c.evidence_ids.length:0)} records</small></span><b>{String(c.score)}</b></button>):<p className="work-empty">No temporal clusters yet. Ingest evidence and run analysis.</p>}{selected&&<Result data={selected}/>}</Shell>}

export function ForecastLaboratory(){const [counts,setCounts]=useState('2,3,2,4,3,5,4,6,5,7,6,8');const run=useMutation({mutationFn:()=>request('/forecast/compare',{method:'POST',headers:{'Content-Type':'application/json'},body:json({counts:counts.split(',').map(x=>Number(x.trim()))})})});return <Shell title="Forecast laboratory" description="Compare six forecasting methods using expanding-window validation on your count series."><div className="work-controls"><input aria-label="Count series" value={counts} onChange={e=>setCounts(e.target.value)}/><button className="button primary" onClick={()=>run.mutate()} disabled={run.isPending}>Compare models</button></div><Status error={run.error}/>{Boolean(run.data)&&<Result data={run.data}/>}</Shell>}

export function CouncilPage(){
  const opportunities=useQuery({queryKey:['opportunities'],queryFn:()=>list('/opportunities')});
  const [selected,setSelected]=useState<Item|null>(null);
  const investigation=useMutation({mutationFn:(id:string)=>request(`/council/investigate/${id}`,{method:'POST'})});
  return <Shell title="AI council" description="Ten specialists investigate a selected opportunity through evidence retrieval and analytical tools.">
    <Status error={opportunities.error||investigation.error}/>
    {opportunities.data?.map(o=><div className="work-row" key={String(o.id)}><span><strong>{label(o)}</strong><small>{String(o.status)} ? {Array.isArray(o.reviews)?o.reviews.length:0} checks</small></span><button className="button secondary" onClick={()=>{setSelected(o);investigation.mutate(String(o.id))}} disabled={investigation.isPending}>Investigate</button></div>)}
    {selected&&<p className="work-empty">Investigating {label(selected)}</p>}
    {Boolean(investigation.data)&&<Result data={investigation.data}/>}</Shell>
}

export function ForgeStudio(){const qc=useQueryClient();const proposals=useQuery({queryKey:['forge-proposals'],queryFn:()=>list('/forge/proposals')});const builds=useQuery({queryKey:['forge-builds'],queryFn:()=>list('/forge/builds')});const [spec,setSpec]=useState(json({title:'Efficiency analysis',input_columns:['group','input','output'],steps:[{op:'feature_ratio',numerator:'output',denominator:'input',output:'efficiency'},{op:'aggregate',column:'efficiency',by:['group'] }]}));const [rows,setRows]=useState(json([{group:'A',input:2,output:1},{group:'A',input:4,output:3}]));const [error,setError]=useState('');const [output,setOutput]=useState<unknown>(null);const propose=async()=>{setError('');try{await request('/forge/proposals',{method:'POST',headers:{'Content-Type':'application/json'},body:json(JSON.parse(spec))});void qc.invalidateQueries({queryKey:['forge-proposals']})}catch(e){setError(String(e))}};const approve=async(id:string)=>{setError('');try{setOutput(await request(`/forge/proposals/${id}/approve`,{method:'POST',headers:{'Content-Type':'application/json'},body:json(JSON.parse(rows))}));void qc.invalidateQueries({queryKey:['forge-builds']})}catch(e){setError(String(e))}};return <Shell title="FORGE studio" description="Compose validated analytical operations, approve a proposal, and execute on new input rows."><div className="work-grid"><label>Solution specification<textarea aria-label="Solution specification" value={spec} onChange={e=>setSpec(e.target.value)}/></label><label>Input rows<textarea aria-label="Input rows" value={rows} onChange={e=>setRows(e.target.value)}/></label></div><button className="button primary" onClick={()=>void propose()}>Save proposal</button><Status error={error||proposals.error||builds.error}/><h2>Awaiting approval</h2>{proposals.data?.map(p=><div className="work-row" key={String(p.id)}><span><strong>{String((p.spec as Item)?.title)}</strong><small>{String(p.id)}</small></span><button className="button secondary" onClick={()=>void approve(String(p.id))}>Approve and execute</button></div>)}<h2>Latest output</h2>{output?<Result data={output}/>:<p className="work-empty">No application execution in this session.</p>}</Shell>}

export function SolutionLibrary(){const solutions=useQuery({queryKey:['solutions'],queryFn:()=>list('/solutions')});const builds=useQuery({queryKey:['forge-builds'],queryFn:()=>list('/forge/builds')});return <Shell title="Solution library" description="Review verified FORGE executions and their reproducible inputs and outputs."><h2>Compositional builds</h2>{builds.data?.map(b=><details className="work-row" key={String(b.id)}><summary>{String((b.output as Item)?.title)} · {String(b.status)}</summary><Result data={b}/></details>)}<h2>Opportunity proposals</h2>{solutions.data?.map(s=><details className="work-row" key={String(s.id)}><summary>{label(s)}</summary><Result data={s}/></details>)}</Shell>}

export function ReplayLaboratory(){
  const [horizon,setHorizon]=useState(7);const [history,setHistory]=useState(14);
  const [asOf,setAsOf]=useState('');
  const run=useMutation({mutationFn:()=>request(`/replay?horizon_days=${horizon}&min_history_days=${history}`)});
  const snapshot=useMutation({mutationFn:()=>request(`/replay/snapshot?as_of=${encodeURIComponent(new Date(asOf).toISOString())}`)});
  return <Shell title="Historical replay laboratory" description="Recompute a cutoff snapshot and compare chronological count forecasts with persistence.">
    <div className="work-controls"><label>Horizon days<input type="number" min="1" max="90" value={horizon} onChange={e=>setHorizon(Number(e.target.value))}/></label><label>History days<input type="number" min="1" max="365" value={history} onChange={e=>setHistory(Number(e.target.value))}/></label><button className="button primary" onClick={()=>run.mutate()}>Run count replay</button></div>
    <div className="work-controls"><input aria-label="Historical cutoff" type="datetime-local" value={asOf} onChange={e=>setAsOf(e.target.value)}/><button className="button secondary" onClick={()=>snapshot.mutate()} disabled={!asOf||snapshot.isPending}>Compute snapshot</button></div>
    <Status error={run.error||snapshot.error}/>{Boolean(run.data)&&<Result data={run.data}/ >}{Boolean(snapshot.data)&&<Result data={snapshot.data}/ >}
  </Shell>
}

export function EvaluationCenter(){const runs=useQuery({queryKey:['runs'],queryFn:()=>list('/runs')});const replay=useQuery({queryKey:['replay'],queryFn:()=>request('/replay')});return <Shell title="Evaluation center" description="Observed replay errors and execution counts from local records. No benchmark superiority is inferred."><Status error={runs.error||replay.error}/><h2>Replay metrics</h2>{Boolean(replay.data)&&<Result data={replay.data}/>}<h2>Analysis executions</h2><p>{runs.data?.length??0} persisted runs</p></Shell>}

export function EngineeringCenter(){
  const qc=useQueryClient();
  const runs=useQuery({queryKey:['runs'],queryFn:()=>list('/runs')});
  const audit=useQuery({queryKey:['audit'],queryFn:()=>list('/audit')});
  const jobs=useQuery({queryKey:['jobs'],queryFn:()=>list('/jobs'),refetchInterval:2000});
  const control=useMutation({mutationFn:({id,action}:{id:string;action:string})=>request(`/jobs/${id}/${action}`,{method:'POST'}),onSuccess:()=>void qc.invalidateQueries({queryKey:['jobs']})});
  return <Shell title="Engineering control center" description="Inspect persisted analysis jobs, run summaries, and audit events.">
    <Status error={runs.error||audit.error||jobs.error||control.error}/><h2>Jobs</h2>
    {jobs.data?.map(j=><div className="work-row" key={String(j.id)}><span><strong>{String(j.kind)} ? {String(j.status)}</strong><small>{String(j.progress)} ? {String(j.updated_at)}</small></span><div className="work-controls">{j.status==='running'&&<button className="button secondary" onClick={()=>control.mutate({id:String(j.id),action:'pause'})}>Pause</button>}{j.status==='paused'&&<button className="button secondary" onClick={()=>control.mutate({id:String(j.id),action:'resume'})}>Resume</button>}{['queued','running','paused'].includes(String(j.status))&&<button className="button secondary" onClick={()=>control.mutate({id:String(j.id),action:'cancel'})}>Cancel</button>}{['failed','cancelled'].includes(String(j.status))&&<button className="button secondary" onClick={()=>control.mutate({id:String(j.id),action:'retry'})}>Retry</button>}</div></div>)}
    <h2>Runs</h2>{runs.data?.map(r=><details className="work-row" key={String(r.id)}><summary>{String(r.created_at)} ? {String(r.documents)} documents</summary><Result data={r}/></details>)}
    <h2>Audit trail</h2>{audit.data?.map(a=><div className="work-row" key={String(a.id)}><span><strong>{String(a.action)}</strong><small>{String(a.created_at)}</small></span></div>)}
  </Shell>
}

export function SettingsPage(){
  const ai=useQuery({queryKey:['ai-status'],queryFn:()=>request('/ai/status') as Promise<Item>,refetchInterval:10000});
  const insights=useQuery({queryKey:['ai-insights'],queryFn:()=>list('/ai/insights'),refetchInterval:10000});
  const models=useQuery({queryKey:['models'],queryFn:()=>list('/models')});
  const check=useMutation({mutationFn:()=>request('/ai/check',{method:'POST'}) as Promise<Item>,onSuccess:()=>void ai.refetch()});
  const [question,setQuestion]=useState('');const [dataset,setDataset]=useState('');const [answer,setAnswer]=useState<Item|null>(null);
  const datasets=useQuery({queryKey:['datasets'],queryFn:()=>list('/datasets')});
  const chat=useMutation({mutationFn:()=>request('/ai/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:json({question,dataset_id:dataset||null})}) as Promise<Item>,onSuccess:r=>setAnswer(r)});
  return <Shell title="AI settings and assistant" description="Server-side Groq configuration, live provider telemetry, and evidence-grounded chat.">
    <Status error={ai.error||insights.error||models.error||check.error||chat.error}/>
    <div className="work-row"><span><strong>Groq connection</strong><small>{String(ai.data?.connection??'Checking local API')} · model {String(ai.data?.model??'')}</small></span><button className="button secondary" onClick={()=>check.mutate()} disabled={check.isPending}>{check.isPending?'Checking…':'Verify model availability'}</button></div>
    {check.data&&<p className="work-empty">Model check: {String(check.data.status)} · {String(check.data.model)}</p>}
    <div className="work-grid">{[['Configured',String(ai.data?.configured??false)],['Requests',String(ai.data?.requests??0)],['Successful',String(ai.data?.successes??0)],['Failed',String(ai.data?.failures??0)],['Tokens',String(ai.data?.tokens??0)],['Average latency (ms)',String(ai.data?.average_latency_ms??0)],['Rate limited',String(ai.data?.rate_limited??0)]].map(([name,value])=><div className="work-row" key={name}><strong>{name}</strong><b>{value}</b></div>)}</div>
    <h2>Engine availability</h2>{Boolean(ai.data?.engines)&&Object.entries(ai.data?.engines as Item).map(([name,value])=><div className="work-row" key={name}><strong>{name}</strong><b>{Boolean(value)?'Configured':'Unavailable'}</b></div>)}
    <h2>Recent inference activity</h2>{Array.isArray(ai.data?.recent)?(ai.data.recent as Item[]).map((event,i)=><div className="work-row" key={`${String(event.engine)}-${i}`}><span><strong>{String(event.engine)} · {String(event.status)}</strong><small>{String(event.latency_ms)} ms · {String(event.tokens)} tokens{event.error?` · ${String(event.error)}`:''}</small></span></div>):<p className="work-empty">No inference requests recorded in this process.</p>}
    <h2>Evidence-grounded AI assistant</h2><div className="work-controls"><select aria-label="Assistant dataset" value={dataset} onChange={e=>setDataset(e.target.value)}><option value="">All stored evidence</option>{datasets.data?.map(d=><option key={String(d.id)} value={String(d.id)}>{String(d.name)}</option>)}</select><input aria-label="Assistant question" placeholder="Ask about stored evidence" value={question} onChange={e=>setQuestion(e.target.value)}/><button className="button primary" onClick={()=>chat.mutate()} disabled={!question.trim()||chat.isPending}>{chat.isPending?'Thinking…':'Ask Groq'}</button></div>
    {answer&&<><h3>Answer</h3><Result data={answer}/></>}
    <h2>Analysis insights</h2>{insights.data?.length?insights.data.map((entry,i)=><details className="work-row" key={`${String(entry.run_id)}-${i}`}><summary>{String(entry.created_at)} · {String((entry.items as Item)?.status??'status unavailable')}</summary><Result data={entry.items}/></details>):<p className="work-empty">No Groq-generated analysis insights are recorded. A configured Groq model is required to produce them.</p>}
    <h2>Local and optional model capabilities</h2>{models.data?.map(m=><div className="work-row" key={String(m.id)}><span><strong>{String(m.id)}</strong><small>{String(m.model)} · {String(m.execution)}</small></span><b>{m.available?'Available':'Unavailable'}</b></div>)}
  </Shell>
}
