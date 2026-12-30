import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { request } from './api'
import LineChartView from './LineChart'
import StructuredResult from './StructuredResult'

type Comparison={selected_model:string;estimate:number;lower:number;upper:number;calibration_windows:number;baseline_comparison:{baseline_mae:number;selected_mae:number;measured_mae_reduction:number}|null;model_comparisons:{model:string;status:string;mae?:number;rmse?:number;interval_coverage?:number;windows?:number}[]}
type Simulation={selected_model:string;scenarios:{step:number;adverse:number;baseline:number;favorable:number}[];sensitivity:Record<string,number>;draws:number}

export default function ForecastLabAdvanced(){
  const [counts,setCounts]=useState('2,3,2,4,3,5,4,6,5,7,6,8'),[horizon,setHorizon]=useState(3)
  const values=()=>counts.split(',').map(x=>Number(x.trim()))
  const compare=useMutation({mutationFn:()=>request('/forecast/compare',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({counts:values()})}) as Promise<Comparison>})
  const simulate=useMutation({mutationFn:()=>request('/forecast/scenarios',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({counts:values(),horizon,draws:500})}) as Promise<Simulation>})
  const data=simulate.data
  const chart={tooltip:{trigger:'axis'},xAxis:{type:'category',data:data?.scenarios.map(x=>`+${x.step}`)??[]},yAxis:{type:'value',min:0},series:[
    {type:'line',name:'Adverse',data:data?.scenarios.map(x=>x.adverse)??[]},
    {type:'line',name:'Baseline',data:data?.scenarios.map(x=>x.baseline)??[]},
    {type:'line',name:'Favorable',data:data?.scenarios.map(x=>x.favorable)??[]}]}
  return <section className="collection"><header className="section-header"><div><span className="eyebrow">ORACLE / MODEL EVALUATION</span><h1>Forecast laboratory</h1><p>Compare enabled models on the same walk-forward windows, then simulate bounded scenarios.</p></div></header>
    <div className="work-controls"><input aria-label="Count series" value={counts} onChange={e=>setCounts(e.target.value)}/><label>Horizon<input type="number" min="1" max="6" value={horizon} onChange={e=>setHorizon(Number(e.target.value))}/></label><button className="button primary" onClick={()=>compare.mutate()} disabled={compare.isPending}>Compare models</button><button className="button secondary" onClick={()=>simulate.mutate()} disabled={simulate.isPending}>Simulate scenarios</button></div>
    {(compare.error||simulate.error)&&<p role="alert" className="work-error">{String(compare.error||simulate.error)}</p>}{(compare.isPending||simulate.isPending)&&<p role="status" className="work-empty">Evaluating historical windows…</p>}
    {compare.data&&<><h2>Selected model: {compare.data.selected_model}</h2><p className="work-empty">Next estimate {compare.data.estimate} · interval {compare.data.lower}–{compare.data.upper} · {compare.data.calibration_windows} calibration windows</p><div className="graph-explorer-grid">{compare.data.model_comparisons.map(m=><div className="work-row" key={m.model}><span><strong>{m.model}</strong><small>{m.status} · {m.windows??0} windows</small></span><b>MAE {m.mae??'—'} · RMSE {m.rmse??'—'}</b></div>)}</div><p className="work-empty">Measured MAE difference from naive: {compare.data.baseline_comparison?.measured_mae_reduction??'unavailable'}</p></>}
    {data&&<><h2>Adverse, baseline and favorable paths</h2><LineChartView option={chart} height={280}/><p className="work-empty">{data.draws} residual-bootstrap draws · sensitivity is shown in the technical details.</p><div className="structured-cards">{data.scenarios.map(point=><article className="structured-card" key={point.step}><header><strong>Step +{point.step}</strong></header><div className="structured-facts"><span><small>Adverse</small>{point.adverse}</span><span><small>Baseline</small>{point.baseline}</span><span><small>Favorable</small>{point.favorable}</span></div></article>)}</div><details className="technical-details"><summary>Technical details / Sensitivity</summary><StructuredResult data={data.sensitivity} title="Sensitivity"/></details></>}
  </section>
}
