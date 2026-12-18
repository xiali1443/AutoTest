import {describe,it,expect,vi,beforeEach,afterEach} from 'vitest'
import {mock} from '../mock'
import {formatRate,summarizeMock,classifyMock,usablePassedEvidence,blockedRetestCandidate} from '../reporting'
import {api,client} from '../api'
import type {Run,RunResult,CaseSnapshot} from '../types'
const storage=new Map<string,string>()
beforeEach(()=>{storage.clear();vi.stubGlobal('localStorage',{getItem:(k:string)=>storage.get(k)||null,setItem:(k:string,v:string)=>storage.set(k,v),removeItem:(k:string)=>storage.delete(k)});vi.useFakeTimers();vi.setSystemTime(new Date('2026-01-01T12:00:00Z'))})
afterEach(()=>{vi.useRealTimers();vi.unstubAllGlobals()})
const complete=async(id:string)=>{vi.advanceTimersByTime(10000);return mock.run(id)}
describe('QA v0.2 regression semantics',()=>{
 it('cancellation displays 100% valid assertion rate, 50% completion, one cancellation and two not run',async()=>{
  const cases=(await mock.cases()).items.slice(0,4)
  const r=await mock.createRun({name:'cancel partial',device_id:'virt-01',case_ids:cases.map(c=>c.id),faults:[]})
  vi.advanceTimersByTime(2500);await mock.run(r.id);await mock.cancel(r.id)
  const report=await mock.reportSummary(r.id)
  expect(report).toMatchObject({planned:4,executed:2,asserted:1,passed:1,failed:0,cancelled:1,error:0,not_run:2,pass_rate:100,completion_rate:50})
  const exported=JSON.parse(await (await mock.report(r.id,'json')).text())
  expect(exported.pass_rate).toBe(report.pass_rate)
  expect(exported.not_run).toBe(report.not_run)
  const pass=await mock.createRun({name:'all passed',device_id:'virt-01',case_ids:cases.map(c=>c.id),faults:[]});await complete(pass.id)
  const cmp=await mock.compareReports(r.id,pass.id)
  expect(cmp.fixed).toBe(0);expect(cmp.regressions).toBe(0)
  expect(cmp.items.map(i=>i.change)).toEqual(['unchanged','cancelled','not_run','not_run'])
 })
 it('retrying original snapshot does not switch scripts; latest version incomparable',async()=>{
  const c=(await mock.cases()).items[0]
  await mock.setFaults(['bluetooth_timeout']);const r=await mock.createRun({name:'BT failure',device_id:'virt-01',case_ids:[c.id]});await complete(r.id)
  expect((await mock.reportSummary(r.id)).failed).toBe(1)
  await mock.patchCase(c.id,{script_ref:'demo.hvac.temperature'})
  const original=await mock.retry(r.id);expect((await complete(original.id)).status).toBe('failed')
  const latest=await mock.retry(r.id,true);expect((await complete(latest.id)).status).toBe('passed')
  expect((await mock.compareReports(r.id,latest.id)).items[0]).toMatchObject({change:'not_comparable',comparable:false})
  expect((await mock.compareReports(r.id,latest.id)).fixed).toBe(0)
  await mock.setFaults([]);const fixed=await mock.retry(r.id);await complete(fixed.id);expect((await mock.compareReports(r.id,fixed.id)).fixed).toBe(1)
 })
 it('retains actual relevant retest candidates and rejects unrelated proof; manual separate',async()=>{
  const [bt,hvac]=(await mock.cases()).items
  const r=await mock.createRun({name:'BT failure',device_id:'virt-01',case_ids:[bt.id],faults:['bluetooth_timeout']});await complete(r.id)
  const d=await mock.createDefect({title:'BT',status:'open',severity:'high',run_id:r.id,case_id:bt.id})
  const unrelated=await mock.createRun({name:'HVAC',device_id:'virt-01',case_ids:[hvac.id]});await complete(unrelated.id)
  expect((await mock.retestCandidates(d.id)).items).toHaveLength(0)
  await expect(mock.patchDefect(d.id,{status:'resolved',retest_run_ids:[unrelated.id]})).rejects.toThrow()
  await expect(mock.patchDefect(d.id,{status:'resolved',resolution_method:'manual',resolution_reason:'  '})).rejects.toThrow()
  const manual=await mock.patchDefect(d.id,{status:'resolved',resolution_method:'manual',resolution_reason:'人工确认，不是复测'})
  expect(manual.resolution_method).toBe('manual')
  await mock.patchDefect(d.id,{status:'open'})
  const fixed=await mock.retry(r.id);await complete(fixed.id)
  expect((await mock.retestCandidates(d.id)).items.map(c=>c.run_id)).toEqual([fixed.id])
  const resolved=await mock.patchDefect(d.id,{status:'resolved',retest_run_ids:[fixed.id],resolution_method:'retest'})
  expect(resolved.resolution_method).toBe('retest')
 })
 it('rejects older passing evidence when a newer comparable assertion failed, even if omitted',async()=>{
  const bt=(await mock.cases()).items[0]
  const baseline=await mock.createRun({name:'original failure',device_id:'virt-01',case_ids:[bt.id],faults:['bluetooth_timeout']});await complete(baseline.id)
  const d=await mock.createDefect({title:'source failed',status:'open',severity:'high',run_id:baseline.id,case_id:bt.id})
  const earlierPass=await mock.createRun({name:'early pass',device_id:'virt-01',case_ids:[bt.id],faults:[]});await complete(earlierPass.id)
  const newerFail=await mock.createRun({name:'new failure',device_id:'virt-01',case_ids:[bt.id],faults:['bluetooth_timeout']});await complete(newerFail.id)
  const history=(await mock.retestCandidates(d.id)).items
  const early=history.find(c=>c.run_id===earlierPass.id)!
  expect(early.superseded_by).toBe(newerFail.id)
  expect(blockedRetestCandidate(early)).toBe(true)
  expect(usablePassedEvidence(early)).toBe(false)
  expect(history[0]).toMatchObject({run_id:newerFail.id,latest:true,result_status:'failed',eligible_for_resolution:false})
  await expect(mock.patchDefect(d.id,{status:'resolved',retest_run_ids:[earlierPass.id],resolution_method:'retest'})).rejects.toThrow()
  await expect(mock.patchDefect(d.id,{status:'resolved',retest_run_ids:[earlierPass.id,newerFail.id],resolution_method:'retest'})).rejects.toThrow()
  const newestPass=await mock.createRun({name:'newest pass',device_id:'virt-01',case_ids:[bt.id],faults:[]});await complete(newestPass.id)
  const newest=(await mock.retestCandidates(d.id)).items[0]
  expect(newest.run_id).toBe(newestPass.id);expect(usablePassedEvidence(newest)).toBe(true)
  const closed=await mock.patchDefect(d.id,{status:'resolved',retest_run_ids:[newestPass.id],resolution_method:'retest'})
  expect(closed.resolution_method).toBe('retest')
 })
 it('does not trust a passing candidate without explicit current eligibility',()=>{
  expect(usablePassedEvidence({run_id:'old',result_status:'passed'})).toBe(false)
  expect(blockedRetestCandidate({run_id:'old',result_status:'passed',eligible_for_resolution:false})).toBe(true)
  expect(usablePassedEvidence({run_id:'new',result_status:'passed',eligible_for_resolution:true})).toBe(true)
 })
 it('no valid assertion rate is null and infra error never fixed or regression',()=>{
  const run={id:'r',total:1} as Run
  const failed={status:'error',duration_ms:0} as RunResult
  const pass={status:'passed',duration_ms:0} as RunResult
  const snap={script_ref:'demo',assertion_revision:'1'} as CaseSnapshot
  expect(summarizeMock(run,[failed]).pass_rate).toBeNull()
  expect(formatRate(null)).toBe('—')
  expect(classifyMock(failed,pass,snap,snap).change).toBe('error')
  expect(classifyMock(pass,failed,snap,snap).change).toBe('error')
 })
 it('real adapter requests server canonical JSON and distinct retry endpoints',async()=>{
  storage.set('autotest-data-mode','real')
  const previous=client.defaults.adapter,seen:string[]=[]
  const summary={planned:4,executed:2,asserted:1,passed:1,failed:0,cancelled:1,error:0,not_run:2,pass_rate:100,completion_rate:50,results:[]}
  client.defaults.adapter=async config=>{seen.push(config.url??'');return {data:summary,status:200,statusText:'OK',headers:{},config}}
  try{const response=await api.reportSummary('run-1');expect(response).toEqual(summary);await api.retry('run-1');await api.retry('run-1',true);await api.retestCandidates('def-1');await api.compareReports('left','right');expect(seen).toEqual(['/runs/run-1/report','/runs/run-1/retry','/runs/run-1/retry-latest','/defects/def-1/retest-candidates','/reports/compare'])}finally{client.defaults.adapter=previous}
 })
})
