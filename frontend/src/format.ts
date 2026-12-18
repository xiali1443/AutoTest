export const STATUS:Record<string,{label:string;type:'success'|'warning'|'danger'|'info'|'primary'}> = {
  passed:{label:'通过',type:'success'},failed:{label:'失败',type:'danger'},running:{label:'运行中',type:'primary'},queued:{label:'排队中',type:'warning'},cancelled:{label:'已取消',type:'info'},error:{label:'执行异常',type:'warning'},not_run:{label:'未执行',type:'info'},not_selected:{label:'未纳入计划',type:'info'},online:{label:'在线',type:'success'},offline:{label:'离线',type:'info'},busy:{label:'占用中',type:'warning'},open:{label:'待处理',type:'danger'},in_progress:{label:'处理中',type:'warning'},resolved:{label:'已解决',type:'primary'},closed:{label:'已关闭',type:'success'},reopened:{label:'重新打开',type:'warning'},P0:{label:'P0 · 紧急',type:'danger'},P1:{label:'P1 · 高',type:'warning'},P2:{label:'P2 · 中',type:'primary'},P3:{label:'P3 · 低',type:'info'}
}
export const statusInfo=(s:string)=>STATUS[s]??{label:s,type:'info' as const}
export const timeLabel=(s?:string|null)=>s?new Date(s).toLocaleString('zh-CN',{hour12:false}):'—'
export const shortTime=(s?:string|null)=>s?new Date(s).toLocaleTimeString('zh-CN',{hour12:false}):'—'
export const toText=(v:unknown)=>v===null||v===undefined?'—':typeof v==='object'?JSON.stringify(v):String(v)
export const percent=(n:number)=>Math.max(0,Math.min(100,Math.round(n)))
export const FAULTS=[
  {id:'bluetooth_timeout',label:'蓝牙连接超时',detail:'模拟座舱设备配对无法响应'},
  {id:'hvac_feedback',label:'空调反馈异常',detail:'控制器返回不一致的目标温度'},
  {id:'battery_overheat',label:'电池温度异常',detail:'模拟温度超过告警阈值'},
  {id:'can_drop',label:'CAN 报文丢失',detail:'教学 CAN 信号更新中断'},
  {id:'sensor_anomaly',label:'传感器异常',detail:'模拟非正常的传感器读数'},
  {id:'device_offline',label:'设备离线',detail:'虚拟设备心跳中断'},
  {id:'signal_delay',label:'信号延迟',detail:'模拟消息超过预期响应窗口'}
]
