export type Item = Record<string, unknown>
export type Node = {id:string; label:string; type?:string; kind?:string; confidence?:number; evidence?:string[]}
export type Edge = {source:string; target:string; type?:string; confidence?:number; evidence?:string[]; inferred?:boolean}
const base = (import.meta.env.VITE_API_URL || '') + '/api'
async function read(path:string, options?:RequestInit):Promise<unknown>{let response:Response;try{response=await fetch(base+path,options)}catch{throw new Error('Cannot reach the NEOTRIX API. Check that the local server is running.')}if(!response.ok){const raw=await response.text();let message='';try{const body=JSON.parse(raw);message=typeof body.detail==='string'?body.detail:typeof body.message==='string'?body.message:''}catch{message=raw}throw new Error(message||`Request failed (HTTP ${response.status}).`)}return response.json()}
export function request(path:string, options?:RequestInit):Promise<unknown>{return read(path,options)}
export function list(path:string):Promise<Item[]>{return read(path).then(data=>Array.isArray(data)?data: Array.isArray((data as Item)?.items)?(data as Item).items as Item[]:[])}
export function health():Promise<Item>{return read('/health') as Promise<Item>}
export function analyze():Promise<Item>{return read('/jobs/analyze',{method:'POST'}) as Promise<Item>}
export function requestJob(id:string):Promise<Item>{return read(`/jobs/${encodeURIComponent(id)}`) as Promise<Item>}
export function approveSolution(id:string):Promise<Item>{return read(`/solutions/${encodeURIComponent(id)}/approve`,{method:'POST'}) as Promise<Item>}
export async function ingest(file:File):Promise<Item>{const form=new FormData();form.append('file',file);return read('/ingest',{method:'POST',body:form}) as Promise<Item>}
export async function graph():Promise<{nodes:Node[];edges:Edge[]}>{const data=await read('/graph') as Item;return {nodes:Array.isArray(data.nodes)?data.nodes as Node[]:[],edges:Array.isArray(data.edges)?data.edges as Edge[]:[]}}
export function label(item:Item):string{return String(item.title ?? item.label ?? item.name ?? item.topic ?? item.id ?? 'Untitled')}
export function stamp(value:unknown):string{if(!value)return 'Time unknown';const date=new Date(String(value));return Number.isNaN(date.getTime())?String(value):date.toLocaleString()}
export function score(value:unknown):string{return typeof value==='number'?value.toFixed(2):'—'}
