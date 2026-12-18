<script setup lang="ts">
import {ref,watch,computed} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import {ElMessage} from 'element-plus'
import {Download,Refresh,Warning} from '@element-plus/icons-vue'
import {api,download,dataMode} from '../api'
import {useAuth} from '../auth'
import type {Run,RunResult,ReportSummary,Comparison,ComparisonItem,CaseSnapshot} from '../types'
import {timeLabel,toText} from '../format'
import {formatRate,reportSlices,comparisonLabel,comparisonTag} from '../reporting'
import PageHead from '../components/PageHead.vue'
import StatusTag from '../components/StatusTag.vue'
import ChartPanel from '../components/ChartPanel.vue'
const auth=useAuth(),route=useRoute(),router=useRouter(),mode=dataMode()
const runs=ref<Run[]>([]),selected=ref(''),report=ref<ReportSummary>(),loading=ref(false),reportLoading=ref(false),error=ref(''),query=ref('')
const compare=ref(''),comparison=ref<Comparison>(),comparisonError=ref(''),comparisonLoading=ref(false)
let reportRequest=0,compareRequest=0,listRequest=0
const run=computed(()=>report.value?.run.id===selected.value?report.value.run:runs.value.find(r=>r.id===selected.value))
const filtered=computed(()=>(report.value?.results??[]).filter(r=>!query.value||r.status===query.value))
const rate=computed(()=>formatRate(report.value?.pass_rate))
const pie=computed(()=>({tooltip:{trigger:'item',formatter:'{b}: {c}'},color:['#159d84','#ed7771','#ecb56c','#b794cd','#94a3b8'],series:[{type:'pie',radius:['57%','79%'],label:{show:false},center:['50%','46%'],data:reportSlices(report.value)}],title:{text:rate.value,subtext:'有效断言通过率',left:'center',top:'34%',textStyle:{fontSize:27,color:'#172e40'},subtextStyle:{color:'#78899a'}},legend:{bottom:0,icon:'circle',itemWidth:8,itemHeight:8,textStyle:{fontSize:10,color:'#748496'}}}))
async function load(preferredId?:string){
 const request=++listRequest
 loading.value=true
 if(preferredId!==undefined){selected.value=preferredId;report.value=undefined;comparison.value=undefined;++reportRequest;++compareRequest}
 try{
  const refreshed=(await api.runs()).items.filter(r=>!['queued','running'].includes(r.status))
  const id=preferredId??selected.value
  if(id&&!refreshed.some(r=>r.id===id)){
   try{const r=await api.run(id);if(!['queued','running'].includes(r.status))refreshed.unshift(r)}catch{}
  }
  if(request!==listRequest)return
  runs.value=refreshed
  if(preferredId&& !refreshed.some(r=>r.id===preferredId)){selected.value='';report.value=undefined;reportLoading.value=false;comparisonLoading.value=false;error.value='指定报告不存在、未结束或当前账号无法访问';return}
  selected.value=refreshed.some(r=>r.id===id)?id:refreshed[0]?.id||''
  await getReport()
 }catch(e){if(request===listRequest){error.value=(e as Error).message;reportLoading.value=false;comparisonLoading.value=false}}
 finally{if(request===listRequest)loading.value=false}
}
async function getReport(){const id=selected.value,request=++reportRequest;report.value=undefined;comparison.value=undefined;comparisonError.value='';++compareRequest;if(compare.value===id)compare.value='';if(!id){reportLoading.value=false;return};reportLoading.value=true;error.value='';try{const value=await api.reportSummary(id);if(request!==reportRequest)return;if(typeof value.asserted!=='number'||typeof value.planned!=='number'||typeof value.not_run!=='number'||!('pass_rate'in value))throw new Error('报告缺少 v0.2 统计字段，请确认后端版本');report.value=value;if(compare.value)await loadComparison()}catch(e){if(request===reportRequest)error.value=(e as Error).message}finally{if(request===reportRequest)reportLoading.value=false}}
async function loadComparison(){const left=compare.value,right=selected.value,request=++compareRequest;comparison.value=undefined;comparisonError.value='';comparisonLoading.value=false;if(!left||!right||left===right)return;comparisonLoading.value=true;try{const value=await api.compareReports(left,right);if(request===compareRequest)comparison.value=value}catch(e){if(request===compareRequest)comparisonError.value=(e as Error).message}finally{if(request===compareRequest)comparisonLoading.value=false}}
async function exportReport(fmt:string){if(!selected.value)return;try{download(await api.report(selected.value,fmt),'autotest-'+selected.value+'.'+fmt);ElMessage.success('报告已下载')}catch(e){ElMessage.error((e as Error).message)}}
function createDefect(r:RunResult){router.push({path:'/defects',query:{run_id:selected.value,case_id:r.case_id,title:r.case_name+' · 测试失败',description:r.error_message||'实际：'+toText(r.actual)}})}
function snapshotLabel(s:CaseSnapshot|null|undefined){if(!s)return '无快照';const revision=s.assertion_revision??s.assertion_version;return [s.script_ref,s.version!=null?'业务 v'+s.version:'',revision?'断言版本 '+revision:'断言版本未知'].filter(Boolean).join(' / ')}
function itemStatus(i:ComparisonItem,side:'left'|'right'){return (side==='left'?i.left_status:i.right_status)??i[side]?.status??'not_run'}
function faultLabel(faults?:string[]){return faults?.join('、')||'正常（无注入故障）'}
watch(()=>route.query.id,id=>{void load(typeof id==='string'?id:'')},{immediate:true})
</script>
<template>
<PageHead title="测试报告与分析" subtitle="审查有效断言结果，区分取消、异常、未执行及不可比记录" eyebrow="QUALITY INSIGHTS / REPORTS"><el-button :icon="Refresh" @click="load()" :loading="loading">刷新</el-button><el-dropdown @command="exportReport"><el-button type="primary" :icon="Download" :disabled="!report">报告下载 ▾</el-button><template #dropdown><el-dropdown-menu><el-dropdown-item command="html">HTML 报告</el-dropdown-item><el-dropdown-item command="json">结构化 JSON</el-dropdown-item><el-dropdown-item command="csv">CSV 数据</el-dropdown-item><el-dropdown-item v-if="mode==='real'" command="xlsx">Excel</el-dropdown-item></el-dropdown-menu></template></el-dropdown></PageHead>
<el-alert v-if="error" type="error" :title="error" :closable="false" show-icon class="section-gap"/>
<div class="panel section-gap"><div class="filterbar"><label>当前执行记录</label><el-select v-model="selected" filterable style="min-width:300px" placeholder="选择已结束任务" @change="getReport"><el-option v-for="r in runs" :key="r.id" :label="r.name+' · '+timeLabel(r.created_at)" :value="r.id"/></el-select><StatusTag v-if="run" :status="run.status"/></div></div>
<el-empty v-if="!run&&!loading" description="暂无已完成的测试任务"/><div v-else-if="reportLoading" v-loading="true" class="panel" style="height:250px"/>
<template v-else-if="report&&run">
<div class="report-grid"><div class="panel"><div class="panel-head"><h3>执行结果分布</h3><span class="mini-badge">CANONICAL</span></div><ChartPanel :option="pie" height="250px"/><p class="subtext">有效断言通过率：通过 ÷（通过 + 断言失败）。取消、执行异常和未执行不计入分母。</p><el-alert v-if="report.pass_rate===null" type="info" :closable="false" title="无有效断言，不能计算通过率" show-icon/></div>
<div class="panel"><div class="panel-head"><div><h3>{{run.name}}</h3><p>{{timeLabel(run.created_at)}}</p></div><StatusTag :status="run.status"/></div>
<div class="report-stats qa-report-stats" data-testid="canonical-report-stats"><div><small>计划用例</small><b data-testid="planned">{{report.planned}}</b></div><div><small>已记录执行</small><b data-testid="executed">{{report.executed}}</b></div><div><small>有效断言</small><b data-testid="asserted">{{report.asserted}}</b></div><div><small>通过</small><b data-testid="passed" class="success-text">{{report.passed}}</b></div><div><small>断言失败</small><b data-testid="failed" class="danger-text">{{report.failed}}</b></div><div><small>取消</small><b data-testid="cancelled">{{report.cancelled}}</b></div><div><small>执行异常</small><b data-testid="error">{{report.error}}</b></div><div><small>未执行</small><b data-testid="not-run">{{report.not_run}}</b></div></div>
<div class="qa-rate-strip"><div><small>有效断言通过率</small><b data-testid="pass-rate">{{rate}}</b></div><div><small>执行完成度（记录 ÷ 计划）</small><b data-testid="completion-rate">{{formatRate(report.completion_rate)}}</b></div><div><small>记录执行总耗时</small><b>{{(report.duration_ms/1000).toFixed(2)}} s</b></div></div><p class="subtext">完成度包含已返回的取消和异常记录，不代表通过率。真实模式采用服务端同一口径，Mock 为独立演示。</p></div></div>
<section class="panel"><div class="panel-head"><h3>用例执行明细</h3><el-select v-model="query" clearable placeholder="所有记录状态" style="width:160px"><el-option label="通过" value="passed"/><el-option label="断言失败" value="failed"/><el-option label="取消" value="cancelled"/><el-option label="执行异常" value="error"/></el-select></div><p class="subtext" v-if="report.not_run>0">{{report.not_run}} 条计划用例尚未产生执行记录，不在此表中。</p><el-table :data="filtered" stripe empty-text="没有匹配的执行记录"><el-table-column label="测试用例" min-width="190"><template #default="{row}"><b>{{row.case_name}}</b><small class="subtext mono">{{row.case_id}}</small></template></el-table-column><el-table-column prop="module" label="模块" width="110"/><el-table-column label="结果" width="105"><template #default="{row}"><StatusTag :status="row.status"/></template></el-table-column><el-table-column label="预期" min-width="120"><template #default="{row}">{{toText(row.expected)}}</template></el-table-column><el-table-column label="实际" min-width="120"><template #default="{row}">{{toText(row.actual)}}</template></el-table-column><el-table-column label="失败 / 中断原因" min-width="140"><template #default="{row}"><span :class="{'danger-text':row.status==='failed'}">{{row.error_message||'—'}}</span></template></el-table-column><el-table-column prop="duration_ms" label="耗时 ms" width="95"/><el-table-column label="操作" width="105" v-if="auth.canEditDefect"><template #default="{row}"><el-button v-if="row.status==='failed'" type="danger" link :icon="Warning" @click="createDefect(row)">登记缺陷</el-button></template></el-table-column></el-table></section>
<section class="panel qa-comparison"><div class="panel-head"><div><h3>逐用例复测对比</h3><p>选择基准记录（左），当前报告为复测记录（右）。仅可比的有效断言计入本次修复或回归。两次历史记录的对比不能证明缺陷当前已解决；须另行核对最新有效复测。</p></div><el-select v-model="compare" filterable clearable placeholder="选择基准执行记录" style="width:260px" @change="loadComparison"><el-option v-for="r in runs.filter(r=>r.id!==selected)" :key="r.id" :label="r.name+' · '+timeLabel(r.created_at)" :value="r.id"/></el-select></div>
<el-alert v-if="comparisonError" type="error" :title="comparisonError" :closable="false" show-icon/><div v-if="comparisonLoading" v-loading="true" style="min-height:100px"/><el-empty v-else-if="!comparison" description="请选择基准记录进行断言级对照" :image-size="60"/>
<template v-else><div class="qa-compare-summary"><div>基准 <b>{{comparison.left.name}}</b><small>{{faultLabel(comparison.left.faults)}}</small></div><span>→</span><div>复测 <b>{{comparison.right.name}}</b><small>{{faultLabel(comparison.right.faults)}}</small></div></div><div class="qa-rate-strip"><div><small>本次对比有效修复</small><b class="success-text" data-testid="fixed-count">{{comparison.fixed}}</b></div><div><small>本次对比有效回归</small><b class="danger-text" data-testid="regression-count">{{comparison.regressions}}</b></div><div><small>断言身份不可比</small><b>{{comparison.items.filter(i=>i.change==='not_comparable').length}}</b></div></div>
<el-table :data="comparison.items" stripe><el-table-column label="用例 / 快照" min-width="220"><template #default="{row}"><b>{{row.left?.case_name||row.right?.case_name||row.case_id}}</b><small class="subtext mono">{{row.case_id}}</small><small class="subtext">左：{{snapshotLabel(row.left_snapshot)}}<br/>右：{{snapshotLabel(row.right_snapshot)}}</small></template></el-table-column><el-table-column label="基准结果" width="112"><template #default="{row}"><StatusTag :status="itemStatus(row,'left')"/></template></el-table-column><el-table-column label="复测结果" width="112"><template #default="{row}"><StatusTag :status="itemStatus(row,'right')"/></template></el-table-column><el-table-column label="比较分类" width="130"><template #default="{row}"><el-tag :type="comparisonTag(row.change)">{{comparisonLabel(row.change)}}</el-tag></template></el-table-column><el-table-column label="解释 / 条件差异" min-width="200"><template #default="{row}"><p>{{row.reason||(row.comparable?'脚本和断言版本一致':'无可比有效断言')}}</p><small v-if="row.conditions_changed??comparison?.conditions_changed" class="subtext qa-warning">故障条件不同：{{faultLabel(row.left_faults??comparison?.conditions?.left.faults??comparison?.left.faults)}} → {{faultLabel(row.right_faults??comparison?.conditions?.right.faults??comparison?.right.faults)}}</small></template></el-table-column></el-table></template>
</section></template></template>
