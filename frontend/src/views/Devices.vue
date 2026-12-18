<script setup lang="ts">
import {ref,onMounted,onBeforeUnmount} from 'vue'
import {useRouter} from 'vue-router'
import {Refresh,Connection,Monitor,VideoPlay} from '@element-plus/icons-vue'
import {api,dataMode} from '../api';import type {Device,Project,Reservation} from '../types';import {ElMessage} from 'element-plus'
import {useAuth} from '../auth'
import {timeLabel} from '../format'
import PageHead from '../components/PageHead.vue';import StatusTag from '../components/StatusTag.vue'
const auth=useAuth(),mode=dataMode(),router=useRouter(),reserveDialog=ref(false),selected=ref<Device>(),reservations=ref<Reservation[]>([]),range=ref<[Date,Date]|null>(null),devices=ref<Device[]>([]),projects=ref<Project[]>([]),error=ref(''),loading=ref(false)
async function load(){loading.value=true;try{const[d,p]=await Promise.all([api.devices(),api.projects()]);devices.value=d.items;projects.value=p.items;error.value=''}catch(e){error.value=(e as Error).message}finally{loading.value=false}}
async function openReservation(d:Device){selected.value=d;range.value=null;reserveDialog.value=true;try{reservations.value=(await api.reservations(d.id)).items}catch(e){ElMessage.error((e as Error).message)}}
async function reserve(){if(!selected.value||!range.value)return ElMessage.warning('请选择预约时间范围');try{await api.reserve(selected.value.id,range.value[0].toISOString(),range.value[1].toISOString());ElMessage.success('预约已登记');await openReservation(selected.value)}catch(e){ElMessage.error((e as Error).message)}}
let timer:number
onMounted(()=>{load();timer=window.setInterval(load,10000)});onBeforeUnmount(()=>clearInterval(timer))
</script>
<template>
<PageHead title="设备管理" subtitle="查看虚拟测试资源、在线状态与项目关联" eyebrow="RESOURCE POOL / VIRTUAL DEVICES"><el-button :icon="Refresh" @click="load" :loading="loading">刷新设备</el-button></PageHead>
<el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="section-gap"/>
<div class="device-grid"><section v-for="d in devices" :key="d.id" class="panel device-card"><div class="device-top"><div class="device-icon"><el-icon><Monitor/></el-icon></div><StatusTag :status="d.status"/></div><h3>{{d.name}}</h3><p class="mono subtext">{{d.id}}</p><div class="device-info"><div><span>设备类型</span><b>{{d.kind}}</b></div><div><span>心跳时间</span><b>{{timeLabel(d.heartbeat_at||d.last_seen)}}</b></div><div><span>连接范围</span><b>虚拟软件总线</b></div></div><div class="action-row"><el-button :icon="Connection" @click="router.push('/monitor')">监控</el-button><el-button :icon="VideoPlay" type="primary" plain :disabled="d.status!=='online'" @click="router.push('/runs?new=1')">创建任务</el-button><el-button v-if="mode==='real'" @click="openReservation(d)">预约</el-button></div></section></div>
<el-empty v-if="!devices.length" description="暂无虚拟设备"/>
<section class="panel section-gap"><div class="panel-head"><div><h3>项目资源</h3><p>后端已登记项目</p></div></div><el-table :data="projects" stripe><el-table-column prop="name" label="项目名称" min-width="160"/><el-table-column prop="version" label="版本" width="120"/><el-table-column prop="description" label="说明" min-width="200"/></el-table></section>
<el-dialog v-model="reserveDialog" title="虚拟设备预约" width="620px"><h3>{{selected?.name}}</h3><div v-if="auth.canEdit" class="action-row" style="margin:18px 0"><el-date-picker v-model="range" type="datetimerange" start-placeholder="开始时间" end-placeholder="结束时间" /><el-button type="primary" @click="reserve">登记预约</el-button></div><el-table :data="reservations" empty-text="暂无预约"><el-table-column label="预约用户" prop="user_id" min-width="105"/><el-table-column label="开始时间" min-width="170"><template #default="{row}">{{timeLabel(row.starts_at)}}</template></el-table-column><el-table-column label="结束时间" min-width="170"><template #default="{row}">{{timeLabel(row.ends_at)}}</template></el-table-column></el-table></el-dialog>
</template>
