import {describe,it,expect,vi,beforeEach,afterEach} from 'vitest'
import {expectedEditor,expectedPatch,parseExpected,expectedType} from '../expected-editor'
import {api,client} from '../api'
import {mock} from '../mock'
const storage=new Map<string,string>()
beforeEach(()=>{storage.clear();vi.stubGlobal('localStorage',{getItem:(k:string)=>storage.get(k)||null,setItem:(k:string,v:string)=>storage.set(k,v),removeItem:(k:string)=>storage.delete(k)})})
afterEach(()=>vi.unstubAllGlobals())
describe('typed expected editor QA v0.3',()=>{
 it.each([true,false,0,12.5,null,{target:true,nested:[1,'true',false]},[0,null,'123'],'true','123','{"x":1}','  text  ',''])('preserves untouched typed value %j',value=>{
  const original=expectedEditor(value)
  expect(expectedPatch({...original},original)).toEqual({})
  expect(parseExpected(original)).toEqual(value)
 })
 it('only changes types explicitly, rejects malformed JSON and unsafe numbers',()=>{
  expect(parseExpected({mode:'text',text:'true'})).toBe('true')
  expect(expectedPatch({mode:'json',text:'true'},expectedEditor('true'))).toEqual({expected:true})
  expect(expectedPatch({mode:'json',text:'null'},expectedEditor(true))).toEqual({expected:null})
  expect(parseExpected({mode:'json',text:'[true,{"a":null}]'})).toEqual([true,{a:null}])
  expect(expectedType(null)).toBe('JSON · null')
  for(const invalid of ['{x:1}','[1,]','', 'Infinity', '1e400', '9007199254740993']) expect(()=>parseExpected({mode:'json',text:invalid})).toThrow()
 })
 it('omits expected on actual real adapter PATCH, and transmits explicit JSON null/object',async()=>{
  storage.set('autotest-data-mode','real')
  const old=client.defaults.adapter,seen:Record<string,unknown>[]=[]
  client.defaults.adapter=async config=>{seen.push(JSON.parse(String(config.data)));return {data:{id:'case1'},status:200,statusText:'OK',headers:{},config}}
  try{
   const original=expectedEditor({a:true})
   await api.patchCase('case1',{name:'unrelated',...expectedPatch({...original},original)})
   await api.patchCase('case1',expectedPatch({mode:'json',text:'null'},original))
   await api.patchCase('case1',expectedPatch({mode:'json',text:'{"a":[1,false]}'},original))
   expect(seen).toEqual([{name:'unrelated'},{expected:null},{expected:{a:[1,false]}}])
  }finally{client.defaults.adapter=old}
 })
 it('mock case retains typed data on unrelated patch and explicit replacement',async()=>{
  storage.set('autotest-data-mode','mock')
  const baseline=(await mock.cases()).items[0]
  const c=await api.createCase({...baseline,name:'typed QA',expected:{n:0,items:[true,null]}})
  const original=expectedEditor(c.expected)
  await api.patchCase(c.id,{name:'renamed',...expectedPatch({...original},original)})
  expect((await api.cases()).items.find(x=>x.id===c.id)?.expected).toEqual({n:0,items:[true,null]})
  await api.patchCase(c.id,expectedPatch({mode:'json',text:'null'},original))
  expect((await api.cases()).items.find(x=>x.id===c.id)?.expected).toBeNull()
 })
})
