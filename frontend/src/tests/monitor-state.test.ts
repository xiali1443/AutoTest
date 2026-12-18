import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest'
import {createVehicleMonitor} from '../monitor-state'
import type {Device,Page,SocketEvent,Telemetry} from '../types'
import {mock} from '../mock'
import {api} from '../api'
const page=<T>(items:T[]):Page<T>=>({items,total:items.length,page:1,page_size:items.length})
function deferred<T>(){let resolve!:(value:T)=>void,reject!:(error:unknown)=>void;const promise=new Promise<T>((r,j)=>{resolve=r;reject=j});return {promise,resolve,reject}}
const sample=(device_id:string,t=1,temp=device_id==='A'?66:35):Telemetry=>({device_id,timestamp:new Date(Date.UTC(2026,0,1,0,0,t)).toISOString(),simulated:true,speed_kph:t,rpm:1000,soc_pct:80,voltage_v:380,current_a:20,battery_temp_c:temp,doors:{},bluetooth_connected:true,volume:10,hvac_on:true,hvac_temp_c:22,alerts:[],can_frames:[]})
const devices:Device[]=[{id:'A',name:'A',kind:'virtual',status:'online'},{id:'B',name:'B',kind:'virtual',status:'online'}]
function fixture(){
 const store={
  devices:vi.fn(async()=>page(devices)),
  telemetry:vi.fn(async(id:string)=>sample(id,5)),
  history:vi.fn(async(id:string)=>page([sample(id,1),sample(id,2)])),
  getFaults:vi.fn(async(id:string)=>({faults:id==='A'?['battery_overheat']:[]})),
  setFaults:vi.fn(async(faults:string[],_id:string)=>({faults}))
 }
 const sockets:{event:(e:SocketEvent)=>void;status:(c:boolean)=>void;close:ReturnType<typeof vi.fn>}[]=[]
 const subscribe=vi.fn((event:(e:SocketEvent)=>void,status:(c:boolean)=>void)=>{const close=vi.fn();sockets.push({event,status,close});return close})
 const notify={success:vi.fn(),error:vi.fn(),info:vi.fn()}
 const m=createVehicleMonitor(store,subscribe,notify)
 return {store,sockets,subscribe,notify,m}
}
const event=(data:Telemetry):SocketEvent=>({type:'telemetry',timestamp:data.timestamp,data})
describe('Monitor device selection identity and late response regression',()=>{
 it('does not activate old A replay when B is selected; valid B replay still works',async()=>{
  const {m,store}=fixture();await m.selectDevice('A')
  const pending=deferred<Page<Telemetry>>()
  store.history.mockImplementationOnce(()=>pending.promise)
  const replayA=m.enterReplay()
  expect(m.replayLoading.value).toBe(true)
  await m.selectDevice('B')
  expect(m.deviceId.value).toBe('B')
  expect(m.replayLoading.value).toBe(false)
  pending.resolve(page([sample('A',3,85)]));await replayA
  expect(m.replay.value).toBe(false);expect(m.history.value).toEqual([])
  expect(m.shown.value?.device_id).toBe('B')
  expect(m.shown.value?.battery_temp_c).toBe(35)
  expect(m.activeFaults.value).toEqual([])
  expect(m.samples.value.every(x=>x.device_id==='B')).toBe(true)
  await m.enterReplay();expect(m.replay.value).toBe(true)
  expect(m.shown.value?.device_id).toBe('B')
  m.exitReplay();expect(m.history.value).toEqual([]);m.dispose()
 })
 it('rejects an old A response after A -> B -> A even when device ID matches again',async()=>{
  const {m,store,sockets,notify}=fixture()
  const oldTelemetry=deferred<Telemetry>(),oldFaults=deferred<{faults:string[]}>(),oldHistory=deferred<Page<Telemetry>>()
  store.telemetry.mockImplementationOnce(()=>oldTelemetry.promise)
  store.getFaults.mockImplementationOnce(()=>oldFaults.promise)
  store.history.mockImplementationOnce(()=>oldHistory.promise)
  const first=m.selectDevice('A')
  const oldReplay=deferred<Page<Telemetry>>()
  store.history.mockImplementationOnce(()=>oldReplay.promise)
  const explicitReplay=m.enterReplay()
  await m.selectDevice('B');await m.selectDevice('A')
  sockets[0].event(event(sample('A',30,99)));sockets[0].status(true)
  oldTelemetry.reject(new Error('old A telemetry error'))
  oldFaults.resolve({faults:['can_drop']})
  oldHistory.resolve(page([sample('A',31,99)]));oldReplay.resolve(page([sample('A',32,99)]))
  await Promise.all([first,explicitReplay])
  expect(m.deviceId.value).toBe('A');expect(m.replay.value).toBe(false)
  expect(m.current.value?.speed_kph).toBe(5);expect(m.current.value?.battery_temp_c).toBe(66)
  expect(m.activeFaults.value).toEqual(['battery_overheat'])
  expect(m.series.value.every(x=>x.speed_kph<30)).toBe(true)
  expect(m.error.value).toBe('');expect(m.socket.value).toBe(false)
  expect(notify.error).not.toHaveBeenCalled()
  expect(sockets[0].close).toHaveBeenCalledOnce();m.dispose()
 })
 it('filters foreign rows and ignores slower poll results, stale errors and older socket samples',async()=>{
  const {m,store,sockets}=fixture()
  store.history.mockResolvedValueOnce(page([sample('B',10),sample('A',3),sample('A',2),sample('A',3)]))
  await m.selectDevice('A')
  expect(m.samples.value.map(x=>x.speed_kph)).toEqual([2,3,5])
  const first=deferred<Telemetry>(),second=deferred<Telemetry>()
  store.telemetry.mockImplementationOnce(()=>first.promise).mockImplementationOnce(()=>second.promise)
  const p1=m.poll(true),p2=m.poll(true)
  second.resolve(sample('A',9));await p2;first.resolve(sample('A',6));await p1
  expect(m.current.value?.speed_kph).toBe(9)
  sockets[0].event(event(sample('A',8)));sockets[0].event(event(sample('B',30)))
  expect(m.current.value?.speed_kph).toBe(9)
  const err=deferred<Telemetry>();store.telemetry.mockImplementationOnce(()=>err.promise)
  const p3=m.poll(true)
  await m.selectDevice('B')
  err.reject(new Error('old telemetry error'));await p3
  expect(m.error.value).toBe('');expect(m.current.value?.device_id).toBe('B')
  expect(m.samples.value.every(x=>x.device_id==='B')).toBe(true);m.dispose()
 })
 it('does not reactivate a replay after explicit pending cancellation or unmount',async()=>{
  const {m,store,sockets,notify}=fixture();await m.selectDevice('A')
  const first=deferred<Page<Telemetry>>(),second=deferred<Page<Telemetry>>()
  store.history.mockImplementationOnce(()=>first.promise).mockImplementationOnce(()=>second.promise)
  const p1=m.enterReplay()
  m.exitReplay();first.resolve(page([sample('A',20)]));await p1
  expect(m.replay.value).toBe(false);expect(m.history.value).toEqual([])
  const p2=m.enterReplay();m.dispose()
  second.reject(new Error('old replay error'));await p2
  sockets[0].event(event(sample('A',55)))
  expect(m.current.value?.speed_kph).toBe(5)
  expect(m.replay.value).toBe(false);expect(notify.error).not.toHaveBeenCalled()
  expect(sockets[0].close).toHaveBeenCalledOnce()
 })
 it('does not let a delayed mutation of A alter B fault controls, errors, busy state or messages',async()=>{
  const {m,store,notify}=fixture();await m.selectDevice('A')
  const a=deferred<{faults:string[]}>(),b=deferred<{faults:string[]}>()
  store.setFaults.mockImplementationOnce(()=>a.promise).mockImplementationOnce(()=>b.promise)
  m.faults.value=['can_drop'];const applyA=m.apply()
  expect(store.setFaults).toHaveBeenNthCalledWith(1,['can_drop'],'A')
  await m.selectDevice('B');expect(m.busy.value).toBe(false)
  m.faults.value=['battery_overheat'];const applyB=m.apply()
  expect(store.setFaults).toHaveBeenNthCalledWith(2,['battery_overheat'],'B')
  expect(m.busy.value).toBe(true)
  a.resolve({faults:['can_drop']});await applyA
  expect(m.busy.value).toBe(true);expect(m.activeFaults.value).toEqual([])
  expect(m.faults.value).toEqual(['battery_overheat']);expect(notify.success).not.toHaveBeenCalled()
  b.resolve({faults:['battery_overheat']});await applyB
  expect(m.busy.value).toBe(false);expect(m.activeFaults.value).toEqual(['battery_overheat'])
  expect(notify.success).toHaveBeenCalledOnce();m.dispose()
 })
 it('revalidates same selected device after old mutation settles in a different selection epoch',async()=>{
  const {m,store,notify}=fixture();await m.selectDevice('A')
  const mutation=deferred<{faults:string[]}>()
  store.setFaults.mockImplementationOnce(()=>mutation.promise)
  m.faults.value=['can_drop'];const stale=m.apply()
  await m.selectDevice('B');await m.selectDevice('A')
  expect(m.faultsKnown.value).toBe(false);expect(m.busy.value).toBe(true)
  store.getFaults.mockResolvedValueOnce({faults:['battery_overheat','can_drop']})
  mutation.resolve({faults:['can_drop']});await stale;await Promise.resolve()
  expect(m.activeFaults.value).toEqual(['battery_overheat','can_drop'])
  expect(m.faultsKnown.value).toBe(true);expect(notify.success).not.toHaveBeenCalled()
  m.dispose()
 })
 it('ignores late history, fault, and mutation failures after a device switch',async()=>{
  const {m,store,notify}=fixture()
  const h=deferred<Page<Telemetry>>(),f=deferred<{faults:string[]}>()
  store.history.mockImplementationOnce(()=>h.promise)
  store.getFaults.mockImplementationOnce(()=>f.promise)
  const a=m.selectDevice('A');await m.selectDevice('B')
  h.reject(new Error('old history failure'));f.reject(new Error('old fault failure'));await a
  expect(m.error.value).toBe('');expect(m.faultsKnown.value).toBe(true)
  await m.selectDevice('A')
  const mutation=deferred<{faults:string[]}>();store.setFaults.mockImplementationOnce(()=>mutation.promise)
  const pending=m.apply(true);await m.selectDevice('B')
  mutation.reject(new Error('old mutation failure'));await pending
  expect(m.activeFaults.value).toEqual([]);expect(m.error.value).toBe('')
  expect(notify.error).not.toHaveBeenCalled();m.dispose()
 })
 it('newer WebSocket sample suppresses a stale poll error and refresh can recover fault loading',async()=>{
  const {m,store,sockets}=fixture()
  store.getFaults.mockRejectedValueOnce(new Error('initial fault read failed'))
  await m.selectDevice('A');expect(m.faultsKnown.value).toBe(false)
  await m.refresh();expect(m.faultsKnown.value).toBe(true);expect(m.error.value).toBe('')
  m.faults.value=['can_drop']
  await m.refresh();expect(m.faults.value).toEqual(['can_drop'])
  const stale=deferred<Telemetry>();store.telemetry.mockImplementationOnce(()=>stale.promise)
  const pending=m.poll(true);sockets[0].event(event(sample('A',20)))
  stale.reject(new Error('stale poll failure'));await pending
  expect(m.current.value?.speed_kph).toBe(20);expect(m.error.value).toBe('')
  m.dispose()
 })
 it('ignores older same-device history refresh errors and catalogue results',async()=>{
  const {m,store}=fixture()
  store.history.mockRejectedValueOnce(new Error('history unavailable'))
  await m.selectDevice('A')
  const old=deferred<Page<Telemetry>>(),newer=deferred<Page<Telemetry>>()
  store.history.mockImplementationOnce(()=>old.promise).mockImplementationOnce(()=>newer.promise)
  const p1=m.refresh(),p2=m.refresh()
  newer.resolve(page([sample('A',15)]));await p2
  old.reject(new Error('old history request failure'));await p1
  expect(m.error.value).toBe('');expect(m.samples.value.map(x=>x.speed_kph)).toContain(15)
  const firstList=deferred<Page<Device>>(),secondList=deferred<Page<Device>>()
  store.devices.mockImplementationOnce(()=>firstList.promise).mockImplementationOnce(()=>secondList.promise)
  const l1=m.loadDevices(),l2=m.loadDevices()
  secondList.resolve(page(devices));await l2
  firstList.resolve(page([devices[1]]));await l1
  expect(m.devices.value).toEqual(devices);expect(m.deviceId.value).toBe('A')
  m.dispose()
 })
 it('unmounts before delayed device catalogue without starting a subscription',async()=>{
  const {m,store,subscribe}=fixture(),pending=deferred<Page<Device>>()
  store.devices.mockImplementationOnce(()=>pending.promise)
  const initiating=m.start();m.dispose()
  pending.resolve(page(devices));await initiating
  expect(m.devices.value).toEqual([]);expect(subscribe).not.toHaveBeenCalled()
  expect(store.telemetry).not.toHaveBeenCalled()
 })
})
describe('Mock adapter device identity',()=>{
 const data=new Map<string,string>()
 beforeEach(()=>{data.clear();vi.stubGlobal('localStorage',{getItem:(k:string)=>data.get(k)||null,setItem:(k:string,v:string)=>data.set(k,v),removeItem:(k:string)=>data.delete(k)})})
 afterEach(()=>vi.unstubAllGlobals())
 it('keeps selected telemetry, replay and fault state isolated between Mock devices',async()=>{
  data.set('autotest-data-mode','mock')
  await api.setFaults(['battery_overheat'],'virt-01')
  expect(await api.getFaults('virt-02')).toEqual({faults:[]})
  expect(await (await api.telemetry('virt-02')).battery_temp_c).toBeLessThan(50)
  expect((await api.telemetry('virt-01')).battery_temp_c).toBeGreaterThan(50)
  expect((await api.history('virt-02')).items.every(t=>t.device_id==='virt-02'&&t.battery_temp_c<50)).toBe(true)
  expect((await api.history('virt-01')).items.every(t=>t.device_id==='virt-01'&&t.battery_temp_c>50)).toBe(true)
  await mock.setFaults(['can_drop'],'virt-02')
  expect((await mock.getFaults('virt-01')).faults).toEqual(['battery_overheat'])
  expect((await api.telemetry('virt-02')).can_frames).toEqual([])
 })
})
