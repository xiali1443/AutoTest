import type {TestCase,Device,Run,RunInput,RunResult,Defect,Telemetry,Dashboard,Project,Page,User,RunLog,ReportSummary,Comparison,CaseSnapshot,ComparisonItem,RetestCandidate} from './types'
import {summarizeMock,classifyMock,usablePassedEvidence} from './reporting'
const KEY='autotest-frontend-mock-v1'
const now=()=>new Date().toISOString()
const uuid=()=>crypto.randomUUID()
const seedCases:TestCase[]=[
 {id:'demo-c01',name:'蓝牙设备配对',module:'智能座舱',priority:'high',script_ref:'demo.bluetooth.connect',preconditions:'虚拟座舱已经启动',steps:['连接蓝牙设备','读取连接状态'],expected:'连接状态为 true'},
 {id:'demo-c02',name:'空调温度反馈',module:'智能座舱',priority:'high',script_ref:'demo.hvac.temperature',preconditions:'空调处于开启状态',steps:['设定 23°C','读取温度反馈'],expected:'反馈温度为 23°C'},
 {id:'demo-c03',name:'低电量报警',module:'电池管理',priority:'critical',script_ref:'demo.battery.low',preconditions:'虚拟电池电量降低',steps:['设定电量 12%','检查提示'],expected:'低电量警告出现'},
 {id:'demo-c04',name:'CAN 报文解析',module:'总线通信',priority:'high',script_ref:'demo.can.decode',preconditions:'虚拟总线运行',steps:['接收报文','读取解析信号'],expected:'解析结果与输入一致'},
 {id:'demo-c05',name:'车门开启提示',module:'车身系统',priority:'medium',script_ref:'demo.body.door',preconditions:'虚拟车辆静止',steps:['打开左前门','检查提示'],expected:'左前门开启状态为 true'}
]
const demoDevices:Device[]=[{id:'virt-01',name:'虚拟座舱台架 01',kind:'虚拟 CAN',status:'online'},{id:'virt-02',name:'虚拟车身台架 02',kind:'虚拟 CAN',status:'online'},{id:'virt-03',name:'虚拟电池台架 03',kind:'虚拟 CAN',status:'offline'}]
const projects:Project[]=[{id:'demo-project',name:'虚拟汽车软件验收',version:'v0.1',description:'Standalone mock · 非真实测试数据',status:'active'}]
interface MockRun extends Run {case_snapshots?:CaseSnapshot[];result_records?:RunResult[]}
interface Store {cases:TestCase[];runs:MockRun[];defects:Defect[];faults:string[];deviceFaults?:Record<string,string[]>}
const fresh=():Store=>({cases:structuredClone(seedCases),runs:[],defects:[],faults:[]})
let memory:Store=fresh()
function getStore():Store {try{return JSON.parse(localStorage.getItem(KEY)||'null')||fresh()}catch{return structuredClone(memory)}}
function save(s:Store){const serialized=JSON.stringify(s);memory=JSON.parse(serialized);try{localStorage.setItem(KEY,serialized)}catch{}}
function page<T>(items:T[]):Page<T>{return{items,total:items.length,page:1,page_size:items.length}}
function fail(m:string):never{throw new Error(m)}
function deviceFaults(s:Store,id:string){return s.deviceFaults?.[id]??(id==='virt-01'?s.faults:[])}
function checkDevice(id:string){if(!demoDevices.some(d=>d.id===id))fail('虚拟设备不存在')}
function snapshot(c:TestCase):CaseSnapshot{return {...JSON.parse(JSON.stringify(c)),assertion_revision:'mock-assertion-v1'}}
function makeResult(r:MockRun,c:CaseSnapshot,status?:string):RunResult {
 const bad=isFailed(c,r.faults||[]),resultStatus=status||(bad?'failed':'passed')
 const index=r.case_snapshots?.findIndex(x=>x.id===c.id)??0,start=Date.parse(r.started_at||r.created_at)+1000+Math.max(0,index)*1400
 const finished=resultStatus==='cancelled'?now():new Date(start+1400).toISOString()
 return{run_id:r.id,case_id:String(c.id??c.case_id),case_name:c.name||String(c.id),module:String(c.module||'—'),status:resultStatus,expected:c.expected===undefined?'—':c.expected,actual:resultStatus==='cancelled'?null:bad?'MOCK：未取得预期反馈':c.expected===undefined?'—':c.expected,error_message:resultStatus==='cancelled'?'MOCK：执行取消':bad?'MOCK 演示断言失败':null,duration_ms:resultStatus==='cancelled'?0:1400,started_at:new Date(start).toISOString(),finished_at:finished,logs:['MOCK 数据，非真实引擎执行']}
}
function active(s:Store):Store{
 let changed=false
 for(const run of s.runs){
  if(!['queued','running'].includes(run.status))continue
  const elapsed=(Date.now()-Date.parse(run.started_at||run.created_at))/1000
  // Legacy mock records have no snapshot; never fabricate results from current bindings.
  if(!run.case_snapshots){run.status='error';run.finished_at=now();changed=true;continue}
  if(elapsed<=1)continue
  run.status='running';const target=Math.min(run.total,Math.floor((elapsed-1)/1.4))
  const records=run.result_records??(run.result_records=[])
  for(let i=records.length;i<target;i++){const c=run.case_snapshots[i];if(c)records.push(makeResult(run,c))}
  run.progress=Math.min(100,Math.floor((elapsed-1)/Math.max(run.total*1.4,1.4)*100))
  run.passed=records.filter(x=>x.status==='passed').length
  run.failed=records.filter(x=>x.status==='failed').length
  if(records.length===run.total){run.progress=100;run.status=run.failed?'failed':'passed';run.finished_at=now()}
  changed=true
 }
 if(changed)save(s)
 return s
}
function isFailed(c:CaseSnapshot|undefined,faults:string[]){if(!c)return true;return(c.script_ref.includes('bluetooth')&&faults.includes('bluetooth_timeout'))||(c.script_ref.includes('hvac')&&faults.includes('hvac_feedback'))||(c.script_ref.includes('can')&&faults.includes('can_drop'))||faults.includes('device_offline')}
function createMockRun(input:RunInput,original?:CaseSnapshot[]):Run {
 const s=active(getStore());if(!input.case_ids.length)fail('请选择用例')
 const device=demoDevices.find(x=>x.id===input.device_id)
 if(!device||device.status==='offline'||s.runs.some(r=>r.device_id===device.id&&['queued','running'].includes(r.status)))fail('设备不可用')
 const snaps=original?JSON.parse(JSON.stringify(original)) as CaseSnapshot[]:input.case_ids.map(id=>snapshot(s.cases.find(c=>c.id===id)??fail('用例不存在')))
 const run:MockRun={...input,faults:[...(input.faults??deviceFaults(s,input.device_id))],id:uuid(),status:'queued',progress:0,total:snaps.length,passed:0,failed:0,created_at:now(),started_at:now(),case_snapshots:snaps,result_records:[]}
 s.runs.unshift(run);save(s);return run
}
function compareMock(left:MockRun,right:MockRun):Comparison{
 const conditions_changed=left.device_id!==right.device_id||JSON.stringify([...(left.faults||[])].sort())!==JSON.stringify([...(right.faults||[])].sort())
 const items:ComparisonItem[]=[...new Set([...left.case_ids,...right.case_ids])].map(case_id=>{
  const l=left.result_records?.find(r=>r.case_id===case_id)??null,r=right.result_records?.find(r=>r.case_id===case_id)??null
  const a=left.case_snapshots?.find(s=>s.id===case_id),b=right.case_snapshots?.find(s=>s.id===case_id)
  const lp=left.case_ids.includes(case_id),rp=right.case_ids.includes(case_id)
  const left_status=lp?l?.status??'not_run':'not_selected',right_status=rp?r?.status??'not_run':'not_selected'
  const classification=!lp?{change:'added',reason:'基准未选择此用例',comparable:false}:!rp?{change:'removed',reason:'复测未选择此用例',comparable:false}:classifyMock(l,r,a,b)
  return {case_id,left:l,right:r,left_snapshot:a,right_snapshot:b,left_status,right_status,conditions_changed,left_faults:left.faults,right_faults:right.faults,...classification}
 })
 return{left,right,items,conditions_changed,conditions:{left:{device_id:left.device_id,faults:left.faults||[]},right:{device_id:right.device_id,faults:right.faults||[]}},fixed:items.filter(i=>i.change==='fixed').length,regressions:items.filter(i=>i.change==='regression').length}
}
function eligible(s:Store,d:Defect):RetestCandidate[]{
 const baseline=s.runs.find(r=>r.id===d.run_id)
 const base=baseline?.result_records?.find(x=>x.case_id===d.case_id)
 if(!baseline||!d.case_id||base?.status!=='failed')return[]
 const baseTime=base.finished_at??baseline.finished_at??baseline.created_at
 const rows:RetestCandidate[]=s.runs.filter(r=>r.id!==baseline.id&&['passed','failed'].includes(r.status)&&r.created_at>=baseTime).flatMap(r=>{
 const c=compareMock(baseline,r).items.find(x=>x.case_id===d.case_id)
 return c?.comparable&&['passed','failed'].includes(c.right_status||'')?[{run_id:r.id,run_name:r.name,status:r.status,result_status:c.right_status,created_at:r.created_at,finished_at:c.right?.finished_at??r.finished_at,reason:'相同用例、脚本和断言版本',comparable:true}]:[]
 }).sort((a,b)=>(b.finished_at??b.created_at??'').localeCompare(a.finished_at??a.created_at??'')||b.run_id.localeCompare(a.run_id))
 const latest=rows[0]
 return rows.map(c=>({...c,latest:c.run_id===latest?.run_id,eligible_for_resolution:c.run_id===latest?.run_id&&c.result_status==='passed',superseded_by:c.run_id!==latest?.run_id?latest?.run_id:null,reason:c.run_id===latest?.run_id?c.result_status==='passed'?'最新有效断言通过':'最新有效断言失败':'历史可比断言；已有更新执行结果'}))
}
function telemetry(t=new Date(), faults:string[]=[],id='virt-01'):Telemetry {
 const x=t.getTime()/1000;const speed=Math.max(0,Math.round(48+18*Math.sin(x/11)+6*Math.sin(x/3)));const battery= faults.includes('battery_overheat')?67: Math.round((35+Math.sin(x/8)*3)*10)/10;
 return {timestamp:t.toISOString(),device_id:id,simulated:true,speed_kph:speed,rpm:speed*31+600,soc_pct:78,voltage_v:382.1,current_a:Math.round(30+Math.sin(x/3)*12),battery_temp_c:battery,doors:{front_left:false,front_right:false,rear_left:false,rear_right:false},windows:{front_left:false,front_right:false,rear_left:false,rear_right:false},bluetooth_connected:!faults.includes('bluetooth_timeout'),volume:17,hvac_on:true,hvac_temp_c:faults.includes('hvac_feedback')?28:23,alerts:faults.map(x=>'模拟故障 · '+x),can_frames:faults.includes('can_drop')?[]:[{timestamp:t.toISOString(),can_id:'0x101',name:'DEMO_POWER',data:[speed,0,11,0,0,0,0,0],dlc:8},{timestamp:t.toISOString(),can_id:'0x102',name:'DEMO_BATTERY',data:[78,38,0,Math.floor(battery),0,0,0,0],dlc:8},{timestamp:t.toISOString(),can_id:'0x103',name:'DEMO_COCKPIT',data:[17,23,1,0,0,0,0,0],dlc:8}],lights_on:true,seatbelt_fastened:true,locked:false,display_on:true}
}
export const mock={
 async login(username:string,password:string){if(!username||!password)fail('请输入账号和密码');return{access_token:'mock-session',user:{id:'mock-admin',username,role:'admin',display_name:'模拟管理员'} as User}},
 async me():Promise<User>{return{id:'mock-admin',username:'admin',role:'admin',display_name:'模拟管理员'}},
 async cases(){return page(getStore().cases)},
 async createCase(c:Omit<TestCase,'id'>){const s=getStore();const item={...c,id:uuid(),version:1,created_at:now()};s.cases.unshift(item);save(s);return item},
 async patchCase(id:string,c:Partial<TestCase>){const s=getStore();let item=s.cases.find(x=>x.id===id);if(!item)return fail('找不到用例');Object.assign(item,c,{version:(item.version??1)+1});save(s);return item},
 async deleteCase(id:string){const s=getStore();s.cases=s.cases.filter(x=>x.id!==id);save(s)},
 async devices(){const s=active(getStore());return page(demoDevices.map(d=>({...d,status:s.runs.some(r=>r.device_id===d.id&&['queued','running'].includes(r.status))?'busy' as const:d.status})))},
 async projects(){return page(projects)},
 async runs(){return page(active(getStore()).runs)},
 async run(id:string){return active(getStore()).runs.find(r=>r.id===id)??fail('找不到任务')},
 async createRun(input:RunInput){return createMockRun(input)},
 async cancel(id:string){const s=active(getStore());const run=s.runs.find(x=>x.id===id)??fail('任务不存在');if(!['queued','running'].includes(run.status))fail('任务已结束');if(run.status==='running'&&run.case_snapshots){const records=run.result_records??(run.result_records=[]);const c=run.case_snapshots[records.length];if(c)records.push(makeResult(run,c,'cancelled'))}run.status='cancelled';run.finished_at=now();save(s);return run},
 async retry(id:string,latest=false){const r=active(getStore()).runs.find(x=>x.id===id)??fail('任务不存在');if(['queued','running'].includes(r.status))fail('任务未结束');if(!latest&&!r.case_snapshots)fail('原始执行缺少可核实快照');return createMockRun({name:r.name+(latest?'（当前版本）':'（原快照重试）'),device_id:r.device_id,case_ids:r.case_ids},latest?undefined:r.case_snapshots)},
 async results(id:string):Promise<Page<RunResult>>{const r=active(getStore()).runs.find(x=>x.id===id)??fail('任务不存在');return page(r.result_records??[])},
 async reportSummary(id:string):Promise<ReportSummary>{const r=active(getStore()).runs.find(x=>x.id===id)??fail('任务不存在');return summarizeMock(r,r.result_records??[])},
 async compareReports(leftId:string,rightId:string):Promise<Comparison>{const s=active(getStore());const l=s.runs.find(x=>x.id===leftId)??fail('基准任务不存在');const r=s.runs.find(x=>x.id===rightId)??fail('复测任务不存在');return compareMock(l,r)},
 async logs(id:string):Promise<Page<RunLog>>{const run=await mock.run(id);const logs:RunLog[]=[{timestamp:run.created_at,level:'INFO',message:'[MOCK] 演示任务已创建'}];if(run.status!=='queued')logs.push({timestamp:run.started_at||run.created_at,level:'INFO',message:'[MOCK] 模拟设备准备完成'});if(run.finished_at)logs.push({timestamp:run.finished_at,level:run.status==='failed'?'ERROR':'INFO',message:'[MOCK] 状态：'+run.status});return page(logs)},
 async defects(){return page(getStore().defects)},
 async createDefect(input:Omit<Defect,'id'>){const s=getStore();if(['resolved','closed'].includes(input.status))fail('新增缺陷应先登记为待处理');const d={...input,id:uuid(),created_at:now(),retest_run_ids:[]};s.defects.unshift(d);save(s);return d},
 async retestCandidates(id:string){const s=active(getStore());const d=s.defects.find(x=>x.id===id)??fail('缺陷不存在');return page(eligible(s,d))},
 async patchDefect(id:string,input:Partial<Defect>){const s=active(getStore()),d=s.defects.find(x=>x.id===id)??fail('缺陷不存在'),candidates=eligible(s,d),refs=input.retest_run_ids??d.retest_run_ids??[],status=input.status??d.status
 if(input.retest_run_ids&&refs.some(id=>!candidates.some(c=>c.run_id===id)))fail('复测记录与原断言不可比')
 if(['resolved','closed'].includes(status)){
  const keep=['resolved','closed'].includes(d.status)&&!!d.resolution_method&&!input.resolution_method&&!input.retest_run_ids&&(d.status===status||d.resolution_method==='manual'||candidates.some(c=>refs.includes(c.run_id)&&usablePassedEvidence(c)))
  if(!keep){const method=input.resolution_method??'retest';if(method==='manual'){if(!input.resolution_reason?.trim())fail('人工解决需说明理由')}else if(method!=='retest'||!candidates.some(c=>refs.includes(c.run_id)&&usablePassedEvidence(c)))fail('解决缺陷需要原断言复测通过或明确人工理由');input={...input,resolution_method:method,resolution_reason:method==='manual'?input.resolution_reason?.trim():null,resolved_by:'mock-admin',resolved_at:now()}}
 }else input={...input,resolution_method:null,resolution_reason:null,resolved_by:null,resolved_at:null}
 Object.assign(d,input);save(s);return d},
 async dashboard():Promise<Dashboard>{const s=active(getStore());const rows=s.runs.flatMap(r=>r.result_records??[]),assertions=rows.filter(r=>['passed','failed'].includes(r.status)),passed=assertions.filter(r=>r.status==='passed').length;const groups=new Map<string,{total:number;passed:number;failed:number}>();for(const r of assertions){const x=groups.get(r.module)||{total:0,passed:0,failed:0};x.total++;x[r.status as 'passed'|'failed']++;groups.set(r.module,x)}const trend=Array.from({length:7},(_,i)=>{const date=new Date(Date.now()-(6-i)*86400000).toISOString().slice(0,10);const rs=s.runs.filter(r=>r.created_at.slice(0,10)===date).flatMap(r=>r.result_records??[]);return{date,passed:rs.filter(r=>r.status==='passed').length,failed:rs.filter(r=>r.status==='failed').length}});return{total_runs:s.runs.length,pass_rate:assertions.length?passed/assertions.length*100:null,online_devices:2,open_defects:s.defects.filter(d=>d.status!=='closed').length,trend,modules:[...groups].map(([module,counts])=>({module,...counts})),recent_runs:s.runs.slice(0,6)}},
 async telemetry(id='virt-01'){checkDevice(id);return telemetry(new Date(),deviceFaults(getStore(),id),id)},
 async history(id='virt-01'){checkDevice(id);const fs=deviceFaults(getStore(),id);return page(Array.from({length:30},(_,i)=>telemetry(new Date(Date.now()-(29-i)*2000),fs,id)))},
 async setFaults(faults:string[],id='virt-01'){checkDevice(id);const s=getStore();s.deviceFaults={...s.deviceFaults,[id]:[...faults]};if(id==='virt-01')s.faults=[...faults];save(s);return {faults:[...faults]}},
 async getFaults(id='virt-01'){checkDevice(id);return {faults:deviceFaults(getStore(),id)}},
 async report(id:string,format:string):Promise<Blob>{const summary=await mock.reportSummary(id);const run=summary.run;const rs=summary.results;if(format==='json')return new Blob([JSON.stringify(summary,null,2)],{type:'application/json'});if(format==='csv')return new Blob(['"MOCK","case","status"\n'+rs.map(r=>['MOCK',r.case_name,r.status].map(s=>'"'+s.replace(/"/g,'""')+'"').join(',')).join('\n')],{type:'text/csv'});const esc=(s:string)=>s.replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]||c));return new Blob(['<!DOCTYPE html><meta charset="utf-8"><h1>MOCK · '+esc(run.name)+'</h1><p>此报告不是实际引擎结果。</p><p>计划 '+summary.planned+' · 有效断言 '+summary.asserted+' · 通过 '+summary.passed+' · 失败 '+summary.failed+' · 取消 '+summary.cancelled+' · 异常 '+summary.error+' · 未执行 '+summary.not_run+' · 通过率 '+(summary.pass_rate===null?'无有效断言':summary.pass_rate+'%')+' · 完成度 '+summary.completion_rate+'%</p><ul>'+rs.map(r=>'<li>'+esc(r.case_name)+' — '+esc(r.status)+'</li>').join('')+'</ul>'],{type:'text/html'})}
}
