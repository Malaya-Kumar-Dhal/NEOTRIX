import { useMemo, useState } from 'react'
import type { Item } from './api'

const humanize=(key:string)=>key.replace(/_/g,' ').replace(/\b\w/g,c=>c.toUpperCase())
const display=(value:unknown)=>value==null?'Unavailable':typeof value==='boolean'?value?'Yes':'No':typeof value==='object'?Array.isArray(value)?`${value.length} items`:'Details available':String(value)

/** Typed, compact overview for API objects; full payload remains available on demand. */
export default function StructuredResult({data,title='Result'}:{data:unknown;title?:string}){
  const [query,setQuery]=useState(''),[sortKey,setSortKey]=useState(''),[descending,setDescending]=useState(true)
  const record=Array.isArray(data)?null:data&&typeof data==='object'?data as Item:null
  const entries=useMemo(()=>Object.entries(record??{}).filter(([key,value])=>!['items','nodes','edges','candidate_links','limitations'].includes(key)&&value!==undefined&&value!==null),[record])
  const listKey=record?['items','evidence','paths','findings','results','documents','scenarios','nodes','edges'].find(key=>Array.isArray(record[key])):undefined
  const sourceRows=Array.isArray(data)?data:listKey?record?.[listKey] as unknown[]:[]
  const rows:Item[]=sourceRows.map((row,index)=>row&&typeof row==='object'?row as Item:{id:`value-${index}`,value:row})
  const sortable=rows[0]?Object.keys(rows[0]).filter(key=>rows.every(row=>row[key]==null||['string','number','boolean'].includes(typeof row[key]))):[]
  const filtered=rows.filter(row=>!query||JSON.stringify(row).toLowerCase().includes(query.toLowerCase())).sort((a,b)=>{
    if(!sortKey)return 0
    const left=a[sortKey],right=b[sortKey]
    const order=typeof left==='number'&&typeof right==='number'?left-right:String(left??'').localeCompare(String(right??''))
    return descending?-order:order
  })
  const evidence=record?.evidence_ids??record?.document_ids
  if(data==null)return <div className="work-empty">No {title.toLowerCase()} data is available.</div>
  return <section className="structured-result" aria-label={title}>
    {entries.length>0&&<div className="structured-metrics">{entries.slice(0,8).map(([key,value])=><article className="structured-metric" key={key}><small>{humanize(key)}</small><strong>{display(value)}</strong></article>)}</div>}
    {Array.isArray(evidence)&&evidence.length>0&&<p className="provenance-line"><strong>Evidence:</strong> {evidence.map(String).join(' · ')}</p>}
    {rows.length>0&&<><div className="toolbar structured-search"><input value={query} onChange={event=>setQuery(event.target.value)} placeholder={`Filter ${title.toLowerCase()}`} aria-label={`Filter ${title}`}/>{sortable.length>0&&<><select aria-label={`Sort ${title} by`} value={sortKey} onChange={event=>setSortKey(event.target.value)}><option value="">Source order</option>{sortable.map(key=><option key={key} value={key}>{humanize(key)}</option>)}</select><button className="button secondary" onClick={()=>setDescending(value=>!value)} aria-label="Toggle sort direction">{descending?'Descending':'Ascending'}</button></>}<small>{filtered.length} / {rows.length}</small></div><div className="structured-cards">{filtered.map((row,index)=>{
      const document=row.document&&typeof row.document==='object'?row.document as Item:undefined
      const heading=String(row.label??row.title??row.name??row.term??document?.title??row.id??`${title} ${index+1}`)
      const facts=Object.entries(row).filter(([key,value])=>!['label','title','name','term','id','evidence_ids','document_ids','text','summary','description','document','provenance'].includes(key)&&value!==null&&typeof value!=='object').slice(0,5)
      const sources=row.evidence_ids??row.document_ids
      return <article className="structured-card" key={String(row.id??index)}><header><strong>{heading}</strong>{row.score!=null&&<span className="score">Score {display(row.score)}</span>}</header>
        {Boolean(row.summary??row.description??row.text??document?.text)&&<p>{String(row.summary??row.description??row.text??document?.text).slice(0,280)}</p>}
        {document&&<small className="provenance-line">{String(document.source??'Source unavailable')} · {String(document.id??'Identifier unavailable')}</small>}
        {facts.length>0&&<div className="structured-facts">{facts.map(([key,value])=><span key={key}><small>{humanize(key)}</small>{display(value)}</span>)}</div>}
        {Array.isArray(sources)&&<small className="provenance-line">{sources.length} evidence records · {sources.slice(0,4).map(String).join(', ')}{sources.length>4?'…':''}</small>}
      </article>
    })}</div>{filtered.length===0&&<p className="work-empty">No matching {title.toLowerCase()}.</p>}</>}
    <details className="technical-details"><summary>Technical details / View raw response</summary><pre className="work-result">{JSON.stringify(data,null,2)}</pre></details>
  </section>
}

