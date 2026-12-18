export type ExpectedMode='text'|'json'
export interface ExpectedDraft {mode:ExpectedMode;text:string}
export function expectedEditor(value:unknown):ExpectedDraft {
 if(typeof value==='string'||value===undefined)return {mode:'text',text:typeof value==='string'?value:''}
 return {mode:'json',text:JSON.stringify(value,null,2)}
}
export function expectedType(value:unknown):string{
 if(typeof value==='string')return '文本'
 if(value===null)return 'JSON · null'
 if(Array.isArray(value))return 'JSON · 数组'
 if(typeof value==='object')return 'JSON · 对象'
 if(typeof value==='boolean')return 'JSON · 布尔值'
 if(typeof value==='number')return 'JSON · 数值'
 return '未设置'
}
export function expectedPreview(value:unknown):string{
 return value===undefined?'—':typeof value==='string'?value:JSON.stringify(value)
}
export function parseExpected(draft:ExpectedDraft):unknown {
 if(draft.mode==='text')return draft.text
 try{
  return JSON.parse(draft.text,(_key,value)=>{
   if(typeof value==='number'&&(!Number.isFinite(value)||(Number.isInteger(value)&&!Number.isSafeInteger(value))))throw new Error('数值超出安全范围')
   return value
  })
 }catch(e){throw new Error(e instanceof SyntaxError?'预期结果不是有效 JSON，请检查标点、引号和格式':(e as Error).message)}
}
/** Omit unchanged metadata on PATCH: this preserves original types, including legacy/large numbers. */
export function expectedPatch(draft:ExpectedDraft,original?:ExpectedDraft):{expected?:unknown} {
 if(original&&original.mode===draft.mode&&original.text===draft.text)return {}
 return {expected:parseExpected(draft)}
}
