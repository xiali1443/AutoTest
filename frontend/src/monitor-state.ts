import { computed, reactive, ref } from 'vue'
import type { Device, Page, SocketEvent, Telemetry } from './types'

interface MonitorApi {
 devices():Promise<Page<Device>>
 telemetry(id:string):Promise<Telemetry>
 history(id:string):Promise<Page<Telemetry>>
 getFaults(id:string):Promise<{faults:string[]}>
 setFaults(faults:string[],id:string):Promise<{faults:string[]}>
}
type Subscribe=(event:(event:SocketEvent)=>void,status:(connected:boolean)=>void)=>()=>void
interface Messages {success:(text:string)=>unknown;info:(text:string)=>unknown;error:(text:string)=>unknown}
interface Selection {id:string;epoch:number}
const quiet:Messages={success:()=>{},info:()=>{},error:()=>{}}
const timestamp=(s:Telemetry)=>Date.parse(s.timestamp)
const message=(e:unknown)=>e instanceof Error?e.message:String(e)
/** Every selection has a new epoch, even A -> B -> A. A delayed response can never commit to another epoch. */
export function createVehicleMonitor(api:MonitorApi,subscribe:Subscribe,notify:Messages=quiet){
 const devices=ref<Device[]>([]),selected=ref(''),current=ref<Telemetry>(),series=ref<Telemetry[]>([])
 const history=ref<Telemetry[]>([]),faults=ref<string[]>([]),activeFaults=ref<string[]>([]),faultsKnown=ref(false)
 const socket=ref(false),catalogueError=ref(''),telemetryError=ref(''),historyError=ref(''),faultError=ref('')
 const replay=ref(false),replayLoading=ref(false),playing=ref(false),index=ref(0)
 const mutatingDevices=reactive(new Set<string>())
 const busy=computed(()=>mutatingDevices.has(selected.value))
 const error=computed(()=>catalogueError.value||telemetryError.value||faultError.value||historyError.value)
 let epoch=0,disposed=false,started=false,close=()=>{}
 let pollSequence=0,pendingPoll=0,faultSequence=0,replaySequence=0,successfulSampleRevision=0,historySequence=0,listSequence=0
 let pollTimer:ReturnType<typeof setInterval>|undefined,playTimer:ReturnType<typeof setInterval>|undefined
 const capture=():Selection=>({id:selected.value,epoch})
 const valid=(s:Selection)=>!disposed&&!!s.id&&selected.value===s.id&&epoch===s.epoch
 const belongs=(sample:Telemetry|undefined,id:string):sample is Telemetry=>!!sample&&sample.simulated===true&&!!id&&sample.device_id===id&&Number.isFinite(timestamp(sample))
 const sorted=(rows:Telemetry[],id:string)=>{
  const unique=new Map<number,Telemetry>()
  for(const sample of rows)if(belongs(sample,id))unique.set(timestamp(sample),sample)
  return [...unique.values()].sort((a,b)=>timestamp(a)-timestamp(b))
 }
 // Defensive render check: even if a caller provides wrong identity, neither live nor replay may show it.
 const shown=computed(()=>{const value=replay.value?history.value[index.value]:current.value;return belongs(value,selected.value)?value:undefined})
 const samples=computed(()=>sorted(replay.value?history.value.slice(Math.max(0,index.value-30),index.value+1):series.value,selected.value))
 function acceptTelemetry(sample:Telemetry,s:Selection){
  if(!valid(s)||!belongs(sample,s.id))return false
  if(!current.value||timestamp(sample)>timestamp(current.value)){current.value=sample;++successfulSampleRevision}
  series.value=sorted([sample,...series.value],s.id).slice(-60)
  return true
 }
 async function poll(force=false){
  const s=capture()
  if(!valid(s)||(!force&&pendingPoll!==0))return
  const call=++pollSequence,lastSample=successfulSampleRevision;pendingPoll=call
  try{
   const value=await api.telemetry(s.id)
   if(!valid(s)||call!==pollSequence)return
   if(acceptTelemetry(value,s))telemetryError.value=''
   else telemetryError.value='收到与当前设备不匹配的遥测数据'
  }catch(e){if(valid(s)&&call===pollSequence&&lastSample===successfulSampleRevision)telemetryError.value=message(e)}
  finally{if(valid(s)&&pendingPoll===call)pendingPoll=0}
 }
 async function refreshFaults(s=capture()){
  if(!valid(s)||mutatingDevices.has(s.id))return
  const call=++faultSequence
  try{
   const value=await api.getFaults(s.id)
   if(!valid(s)||call!==faultSequence)return
   // Pending same-device mutation may still alter backend. Wait for its authoritative follow-up.
   if(mutatingDevices.has(s.id))return
   const draftChanged=faultsKnown.value&&JSON.stringify(faults.value)!==JSON.stringify(activeFaults.value)
   if(!draftChanged)faults.value=[...value.faults]
   activeFaults.value=[...value.faults];faultsKnown.value=true;faultError.value=''
  }catch(e){if(valid(s)&&call===faultSequence){faultsKnown.value=false;faultError.value=message(e)}}
 }
 async function preloadHistory(s:Selection){
  const call=++historySequence
  try{
   const value=await api.history(s.id)
   if(!valid(s)||call!==historySequence)return
   // Prefer live samples for duplicate timestamps; history response may be older than live feed.
   series.value=sorted([...value.items,...series.value],s.id).slice(-60)
   historyError.value=''
  }catch(e){if(valid(s)&&call===historySequence)historyError.value=message(e)}
 }
 function exitReplay(){
  ++replaySequence
  replay.value=false;replayLoading.value=false;playing.value=false;index.value=0;history.value=[]
 }
 async function enterReplay(){
  const s=capture()
  if(!valid(s)||replayLoading.value||replay.value)return
  const call=++replaySequence;replayLoading.value=true
  try{
   const value=await api.history(s.id)
   if(!valid(s)||call!==replaySequence)return
   const rows=sorted(value.items,s.id)
   if(!rows.length){notify.info('当前设备暂无可回放历史数据');return}
   ++historySequence;series.value=sorted([...rows,...series.value],s.id).slice(-60);history.value=rows;replay.value=true;index.value=0;playing.value=false;historyError.value=''
  }catch(e){if(valid(s)&&call===replaySequence)notify.error(message(e))}
  finally{if(valid(s)&&call===replaySequence)replayLoading.value=false}
 }
 async function apply(clear=false){
  const s=capture()
  if(!valid(s)||replay.value||replayLoading.value||!faultsKnown.value||mutatingDevices.has(s.id))return
  const target=[...(clear?[]:faults.value)]
  const call=++faultSequence;mutatingDevices.add(s.id)
  try{
   const value=await api.setFaults(target,s.id)
   if(!valid(s)||call!==faultSequence)return
   faults.value=[...value.faults];activeFaults.value=[...value.faults];faultsKnown.value=true;faultError.value=''
   notify.success(clear?'模拟故障已清除':'已应用模拟故障')
   void poll(true)
  }catch(e){
   if(valid(s)&&call===faultSequence){faultError.value=message(e);notify.error(message(e))}
  }finally{
   mutatingDevices.delete(s.id)
   // In A -> B -> A while the first A mutation was pending, never reuse its response.
   // Re-read the actual current A state under the new selection epoch instead.
   const next=capture()
   if(!valid(s)&&valid(next)&&next.id===s.id)void refreshFaults(next)
  }
 }
 async function selectDevice(id:string){
  if(disposed||selected.value===id)return
  // Invalidate old callbacks synchronously before any Vue render or asynchronous request.
  ++epoch;++pollSequence;++faultSequence
  pendingPoll=0
  close();close=()=>{}
  selected.value=id;socket.value=false
  catalogueError.value='';telemetryError.value='';faultError.value='';historyError.value=''
  current.value=undefined;series.value=[];faults.value=[];activeFaults.value=[];faultsKnown.value=false
  exitReplay()
  const s=capture()
  if(!valid(s))return
  try{close=subscribe(event=>{
   if(!valid(s)||event.type!=='telemetry')return
   if(acceptTelemetry(event.data as Telemetry,s))telemetryError.value=''
  },connected=>{if(valid(s))socket.value=connected})}catch{if(valid(s))socket.value=false}
  // Independent read requests: a slow history response must not block current telemetry/fault display.
  await Promise.all([poll(),refreshFaults(s),preloadHistory(s)])
 }
 const deviceId=computed({get:()=>selected.value,set:(id:string)=>{void selectDevice(id)}})
 async function loadDevices(){
  const requestedEpoch=epoch,call=++listSequence
  try{
   const value=await api.devices()
   if(disposed||call!==listSequence)return
   devices.value=value.items
   if(epoch!==requestedEpoch)return
   catalogueError.value=''
   if(!selected.value)await selectDevice(value.items.find(x=>x.status==='online'||x.status==='busy')?.id||value.items[0]?.id||'')
  }catch(e){if(!disposed&&call===listSequence&&epoch===requestedEpoch)catalogueError.value=message(e)}
 }
 async function refresh(){const s=capture();if(!valid(s))return;await Promise.all([poll(true),refreshFaults(s),historyError.value?preloadHistory(s):Promise.resolve()])}
 function start(){
  if(disposed||started)return
  started=true
  pollTimer=setInterval(()=>void poll(),1800)
  playTimer=setInterval(()=>{
   if(replay.value&&playing.value){if(index.value<history.value.length-1)index.value++;else playing.value=false}
  },800)
  return loadDevices()
 }
 function dispose(){
  if(disposed)return
  disposed=true;++epoch;++pollSequence;++faultSequence
  pendingPoll=0;exitReplay();close();close=()=>{}
  clearInterval(pollTimer);clearInterval(playTimer);socket.value=false
 }
 return {devices,deviceId,current,series,history,faults,activeFaults,faultsKnown,socket,error,busy,replay,replayLoading,playing,index,shown,samples,selectDevice,loadDevices,start,dispose,poll,refresh,refreshFaults,enterReplay,exitReplay,apply}
}
