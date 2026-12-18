import {describe,it,expect,vi,beforeEach,afterEach} from 'vitest'
import {mock} from '../mock'
import {reactive} from 'vue'
import {percent,statusInfo,toText} from '../format'
const storage=new Map<string,string>()
beforeEach(()=>{storage.clear();vi.stubGlobal('localStorage',{getItem:(k:string)=>storage.get(k)||null,setItem:(k:string,v:string)=>storage.set(k,v),removeItem:(k:string)=>storage.delete(k)});vi.useFakeTimers();vi.setSystemTime(new Date('2026-01-01T12:00:00Z'))})
afterEach(()=>{vi.useRealTimers();vi.unstubAllGlobals()})
describe('explicit MOCK workflow',()=>{
  it('creates a business test case, runs it, reports failure under fault, records a defect, retries cleanly, exports labeled report',async()=>{
    const login=await mock.login('admin','demo')
    expect(login.access_token).toBe('mock-session')
    const original=(await mock.cases()).items.find(c=>c.script_ref.includes('bluetooth'))!
    const item=await mock.createCase({...original,name:'蓝牙回归'})
    const active=(await mock.devices()).items.find(x=>x.status==='online')!
    const failure=await mock.createRun({name:'蓝牙故障',device_id:active.id,case_ids:reactive([item.id]),faults:reactive(['bluetooth_timeout'])})
    vi.advanceTimersByTime(10000)
    expect((await mock.run(failure.id)).status).toBe('failed')
    expect((await mock.results(failure.id)).items[0].error_message).toContain('MOCK')
    const defect=await mock.createDefect({title:'反馈异常',severity:'high',status:'open',run_id:failure.id,case_id:item.id})
    await mock.patchDefect(defect.id,{status:'closed',resolution_method:'manual',resolution_reason:'Mock 操作演示，不视为复测通过'})
    expect((await mock.defects()).items.find(d=>d.id===defect.id)?.status).toBe('closed')
    const success=await mock.createRun({name:'蓝牙复测',device_id:active.id,case_ids:[item.id],faults:[]})
    vi.advanceTimersByTime(10000)
    expect((await mock.run(success.id)).status).toBe('passed')
    expect(await (await mock.report(success.id,'json')).text()).toContain('"mode": "MOCK"')
  })
  it('validates formatting and status labels',()=>{
    expect(percent(120)).toBe(100);expect(percent(-5)).toBe(0)
    expect(statusInfo('failed').label).toBe('失败');expect(toText({expected:true})).toBe('{"expected":true}')
  })
})
