import type {ReportSummary,Run,RunResult,RetestCandidate,ComparisonItem,CaseSnapshot} from './types'
export function formatRate(v:number|null|undefined,digits=1):string{return typeof v==='number'&&Number.isFinite(v)?v.toFixed(digits)+'%':'—'}
export function reportSlices(s:ReportSummary|undefined){return s?[{name:'通过',value:s.passed},{name:'断言失败',value:s.failed},{name:'取消',value:s.cancelled},{name:'执行异常',value:s.error},{name:'未执行',value:s.not_run}]:[]}
/** Canonical semantics used only for clearly labeled offline MOCK. Real mode consumes API summary. */
export function summarizeMock(run:Run,results:RunResult[]):ReportSummary{
 const count=(s:string)=>results.filter(r=>r.status===s).length
 const passed=count('passed'),failed=count('failed'),cancelled=count('cancelled'),error=count('error'),planned=run.total,executed=passed+failed+cancelled+error,asserted=passed+failed
 return {mode:'MOCK',simulated:true,run,results,planned,executed,asserted,passed,failed,cancelled,error,not_run:Math.max(0,planned-executed),pass_rate:asserted?Math.round(passed/asserted*10000)/100:null,completion_rate:planned?Math.round(executed/planned*10000)/100:0,duration_ms:results.reduce((sum,x)=>sum+(x.duration_ms||0),0)}
}
export function usablePassedEvidence(c:RetestCandidate){return c.comparable!==false&&c.eligible_for_resolution===true&&(c.result_status??c.status)==='passed'}
/** A historical pass is useful context, but superseded passes must not be newly selected as a resolution. */
export function blockedRetestCandidate(c:RetestCandidate){return (c.result_status??c.status)==='passed'&&!usablePassedEvidence(c)}
export function candidateEvidenceLabel(c:RetestCandidate){
 if(usablePassedEvidence(c))return '有效复测通过'
 if(blockedRetestCandidate(c))return c.superseded_by?'历史通过（已被后续断言覆盖）':'历史通过（不可作为当前解决依据）'
 return '相关用例失败'
}

const labels:Record<string,string>={fixed:'已修复',regression:'回归',unchanged:'断言结果未变',changed:'状态变化',not_comparable:'不可比',incomparable:'不可比',added:'新增用例',removed:'移除用例',cancelled:'涉及取消',error:'涉及执行异常',not_run:'涉及未执行'}
export const comparisonLabel=(s:string)=>labels[s]||s
export function comparisonTag(s:string):'success'|'danger'|'warning'|'info'{return s==='fixed'?'success':s==='regression'?'danger':['not_comparable','incomparable','cancelled','error','not_run'].includes(s)?'warning':'info'}
export function classifyMock(left:RunResult|null,right:RunResult|null,a?:CaseSnapshot,b?:CaseSnapshot):Pick<ComparisonItem,'change'|'reason'|'comparable'>{
 if(!a||!b)return{change:'not_comparable',reason:'缺少可核实的执行快照',comparable:false}
 const revA=a.assertion_revision??a.assertion_version,revB=b.assertion_revision??b.assertion_version
 if(a.script_ref!==b.script_ref||!revA||revA!==revB)return{change:'not_comparable',reason:'脚本或断言版本发生变化',comparable:false}
 const l=left?.status??'not_run',r=right?.status??'not_run'
 if(l==='not_run'||r==='not_run')return{change:'not_run',reason:'至少一项计划用例未执行',comparable:false}
 if(l==='cancelled'||r==='cancelled')return{change:'cancelled',reason:'至少一次执行被取消',comparable:false}
 if(l==='error'||r==='error')return{change:'error',reason:'基础设施或执行异常，不是有效断言',comparable:false}
 if(!['passed','failed'].includes(l)||!['passed','failed'].includes(r))return{change:'not_comparable',reason:'不是有效断言',comparable:false}
 return{change:l===r?'unchanged':l==='failed'&&r==='passed'?'fixed':'regression',reason:null,comparable:true}
}
