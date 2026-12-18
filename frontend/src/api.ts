import axios from 'axios'
import { mock } from './mock'
import type { TestCase,Device,Run,RunInput,RunResult,Defect,Telemetry,Dashboard,Project,Page,RunLog,User,SocketEvent,ScriptCase,Reservation,ReportSummary,Comparison,RetestCandidate } from './types'
const MODE_KEY='autotest-data-mode'
export type DataMode='mock'|'real'
export function dataMode():DataMode {const m=localStorage.getItem(MODE_KEY);return m==='mock'||m==='real'?m:import.meta.env.VITE_DATA_MODE==='mock'?'mock':'real'}
export function switchMode(mode:DataMode){localStorage.setItem(MODE_KEY,mode);localStorage.removeItem('autotest-token');location.reload()}
export const token=()=>localStorage.getItem('autotest-token')||''
export const client=axios.create({baseURL:import.meta.env.VITE_API_BASE||'/api/v1',timeout:12000})
client.interceptors.request.use(config=>{if(token())config.headers.Authorization=`Bearer ${token()}`;return config})
client.interceptors.response.use(r=>r,error=>{
 const data=error.response?.data
 if(error.response?.status===401&&token()){localStorage.removeItem('autotest-token');window.dispatchEvent(new Event('autotest-session-expired'))}
 const info=data?.detail??data?.message??error.message??'请求失败'
 const message=Array.isArray(info)?info.map(x=>x.msg||String(x)).join('；'):typeof info==='object'?JSON.stringify(info):String(info)
 return Promise.reject(new Error(message))
})
const m=()=>dataMode()==='mock'
const list=<T>(url:string,params?:Record<string,unknown>)=>client.get<Page<T>>(url,{params:{page:1,page_size:100,...params}}).then(r=>r.data)
const q=(id:string)=>encodeURIComponent(id)
export const api={
 login(username:string,password:string):Promise<{access_token:string;user?:User}>{return m()?mock.login(username,password):client.post('/auth/login',{username,password}).then(r=>r.data)},
 me():Promise<User>{return m()?mock.me():client.get('/auth/me').then(r=>r.data)},
 scripts():Promise<Page<ScriptCase>>{return m()?mock.cases().then(r=>({...r,items:r.items.map(c=>({id:c.script_ref,name:c.name,module:c.module,expected:c.expected}))})):list('/engine/cases')},
 versions(id:string):Promise<Page<Record<string,unknown>>>{return m()?Promise.resolve({items:[],total:0,page:1,page_size:20}):list('/cases/'+q(id)+'/versions')},
 exportCases(format:string):Promise<Blob>{return m()?mock.cases().then(r=>new Blob([JSON.stringify(r.items,null,2)],{type:'application/json'})):client.get('/cases/export',{params:{format},responseType:'blob'}).then(r=>r.data)},
 importCases(file:File):Promise<unknown>{const body=new FormData();body.append('file',file);return m()?Promise.reject(new Error('独立 Mock 不支持 Excel 导入，请使用后端模式')):client.post('/cases/import',body).then(r=>r.data)},
 cases():Promise<Page<TestCase>>{return m()?mock.cases():list('/cases')},
 createCase(c:Omit<TestCase,'id'>):Promise<TestCase>{return m()?mock.createCase(c):client.post('/cases',c).then(r=>r.data)},
 patchCase(id:string,c:Partial<TestCase>):Promise<TestCase>{return m()?mock.patchCase(id,c):client.patch('/cases/'+q(id),c).then(r=>r.data)},
 deleteCase(id:string):Promise<unknown>{return m()?mock.deleteCase(id):client.delete('/cases/'+q(id)).then(r=>r.data)},
 devices():Promise<Page<Device>>{return m()?mock.devices():list('/devices')},
 projects():Promise<Page<Project>>{return m()?mock.projects():list('/projects')},
 dashboard():Promise<Dashboard>{return m()?mock.dashboard():client.get('/dashboard').then(r=>r.data)},
 runs():Promise<Page<Run>>{return m()?mock.runs():list('/runs')},
 run(id:string):Promise<Run>{return m()?mock.run(id):client.get('/runs/'+q(id)).then(r=>r.data)},
 createRun(input:RunInput):Promise<Run>{return m()?mock.createRun(input):client.post('/runs',input).then(r=>r.data)},
 cancel(id:string):Promise<Run>{return m()?mock.cancel(id):client.post('/runs/'+q(id)+'/cancel').then(r=>r.data)},
 retry(id:string,latest=false):Promise<Run>{return m()?mock.retry(id,latest):client.post('/runs/'+q(id)+(latest?'/retry-latest':'/retry')).then(r=>r.data)},
 results(id:string):Promise<Page<RunResult>>{return m()?mock.results(id):list('/runs/'+q(id)+'/results')},
 logs(id:string):Promise<Page<RunLog>>{return m()?mock.logs(id):list('/runs/'+q(id)+'/logs')},
 defects():Promise<Page<Defect>>{return m()?mock.defects():list('/defects')},
 createDefect(input:Omit<Defect,'id'>):Promise<Defect>{return m()?mock.createDefect(input):client.post('/defects',input).then(r=>r.data)},
 patchDefect(id:string,input:Partial<Defect>):Promise<Defect>{const {title,severity,status,assignee,description,retest_run_ids,resolution_method,resolution_reason}=input;const changes=Object.fromEntries(Object.entries({title,severity,status,assignee,description,retest_run_ids,resolution_method,resolution_reason}).filter(([,v])=>v!==undefined)) as Partial<Defect>;return m()?mock.patchDefect(id,changes):client.patch('/defects/'+q(id),changes).then(r=>r.data)},
 reservations(id:string):Promise<Page<Reservation>>{return m()?Promise.resolve({items:[],total:0,page:1,page_size:20}):list('/devices/'+q(id)+'/reservations')},
 reserve(id:string,starts_at:string,ends_at:string):Promise<Reservation>{return m()?Promise.reject(new Error('Mock 不支持设备预约')):client.post('/devices/'+q(id)+'/reservations',{starts_at,ends_at}).then(r=>r.data)},
 telemetry(deviceId?:string):Promise<Telemetry>{return m()?mock.telemetry(deviceId):client.get('/telemetry',{params:{device_id:deviceId}}).then(r=>r.data)},
 history(deviceId?:string):Promise<Page<Telemetry>>{return m()?mock.history(deviceId):list('/telemetry/history',{device_id:deviceId})},
 setFaults(faults:string[],deviceId?:string):Promise<{faults:string[]}>{return m()?mock.setFaults(faults,deviceId):client.post('/faults',{faults,device_id:deviceId}).then(r=>r.data)},
 getFaults(deviceId?:string):Promise<{faults:string[]}>{return m()?mock.getFaults(deviceId):client.get('/faults',{params:{device_id:deviceId}}).then(r=>r.data)},
 reportSummary(id:string):Promise<ReportSummary>{return m()?mock.reportSummary(id):client.get('/runs/'+q(id)+'/report',{params:{format:'json'}}).then(r=>r.data)},
 compareReports(leftRunId:string,rightRunId:string):Promise<Comparison>{return m()?mock.compareReports(leftRunId,rightRunId):client.get('/reports/compare',{params:{left_run_id:leftRunId,right_run_id:rightRunId}}).then(r=>r.data)},
 retestCandidates(id:string):Promise<Page<RetestCandidate>>{return m()?mock.retestCandidates(id):list('/defects/'+q(id)+'/retest-candidates')},
 report(id:string,format='html'):Promise<Blob>{return m()?mock.report(id,format):client.get('/runs/'+q(id)+'/report',{params:{format},responseType:'blob'}).then(r=>r.data)}
}
export function download(blob:Blob,filename:string){const href=URL.createObjectURL(blob);const a=document.createElement('a');a.href=href;a.download=filename;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(href),1500)}
// Reconnect with bounded backoff, and stop permanently when view unmounts.
export function subscribe(onEvent:(event:SocketEvent)=>void,onStatus:(ok:boolean)=>void=()=>{},runId?:string):()=>void {
 let ws:WebSocket|undefined, timer:number|undefined, stopped=false, delay=1000
 if(m())return()=>{}
 function connect(){
  if(stopped||!token())return
  const base=new URL((import.meta.env.VITE_API_BASE||'/api/v1')+'/ws',location.origin);base.protocol=base.protocol==='https:'?'wss:':'ws:';base.searchParams.set('token',token());if(runId)base.searchParams.set('run_id',runId)
  ws=new WebSocket(base.toString());ws.onopen=()=>{delay=1000;onStatus(true)};ws.onmessage=e=>{try{const data=JSON.parse(e.data);if(data.type)onEvent(data)}catch{}}
  ws.onerror=()=>ws?.close();ws.onclose=()=>{onStatus(false);if(!stopped){timer=window.setTimeout(connect,delay);delay=Math.min(delay*2,15000)}}
 }
 connect();return()=>{stopped=true;if(timer)clearTimeout(timer);if(ws){ws.onclose=null;ws.close()}}
}
