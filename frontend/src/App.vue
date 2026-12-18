<script setup lang="ts">
import {computed,ref} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import {useAuth} from './auth'
import {dataMode} from './api'
import {Odometer,DocumentChecked,VideoPlay,Monitor,DataAnalysis,Warning,Connection,Setting,SwitchButton,ArrowRight,Menu,Grid,Expand,Fold} from '@element-plus/icons-vue'
const auth=useAuth(),route=useRoute(),router=useRouter();const compact=ref(false)
const nav=[{label:'总览',items:[{name:'测试工作台',to:'/dashboard',icon:Grid}]},{label:'测试管理',items:[{name:'测试用例',to:'/cases',icon:DocumentChecked},{name:'测试任务',to:'/runs',icon:VideoPlay},{name:'车辆监控中心',to:'/monitor',icon:Odometer},{name:'测试报告',to:'/reports',icon:DataAnalysis},{name:'缺陷管理',to:'/defects',icon:Warning}]},{label:'系统资源',items:[{name:'设备管理',to:'/devices',icon:Connection},{name:'系统设置',to:'/settings',icon:Setting}]}]
const isLogin=computed(()=>route.path==='/login'),monitor=computed(()=>route.path==='/monitor'),isMock=dataMode()==='mock'
function logout(){auth.logout();router.push('/login')}
</script>
<template>
 <router-view v-if="isLogin"/>
 <div v-else :class="['app-shell',{compact,monitor}]">
  <aside class="side">
   <div class="brand"><div class="brand-shape"><svg viewBox="0 0 32 32" fill="none"><path d="M5 22 13 7h7l7 15h-6l-1.7-4h-7L10.5 22H5Z" fill="#49e6b0"/><path d="m14 15 2.3-5 2.3 5H14Z" fill="#101f2c"/></svg></div><div class="brand-text"><strong>AutoTest<span>.</span></strong><small>AUTOMOTIVE QA SYSTEM</small></div></div>
   <div class="workspace"><i class="workspace-icon">A</i><div><strong>汽车软件验证实验室</strong><small>VIRTUAL TEST LAB</small></div><el-icon><ArrowRight/></el-icon></div>
   <nav aria-label="主导航"><section v-for="section in nav" :key="section.label"><div class="nav-label">{{section.label}}</div><router-link v-for="item in section.items" :key="item.to" :to="item.to" :title="item.name" :class="['nav-link',{active:route.path===item.to}]"><el-icon><component :is="item.icon"/></el-icon><span>{{item.name}}</span><i v-if="route.path===item.to" class="nav-indicator"/></router-link></section></nav>
   <div class="side-bottom"><div class="env-info"><i class="live-dot"/><div><b>{{isMock?'独立 Mock 演示':'本地软件仿真'}}</b><small>未连接真实车辆</small></div></div><div class="version">AUTOTEST / V0.2</div></div>
  </aside>
  <main class="main-area">
   <header class="topbar"><div class="breadcrumbs"><button class="icon-btn" aria-label="切换侧栏" @click="compact=!compact"><el-icon><component :is="compact?Expand:Fold"/></el-icon></button><span>工作空间</span><el-icon><ArrowRight/></el-icon><b>{{route.meta.title}}</b></div><div class="top-right"><span class="mode-pill"><i/>{{isMock?'MOCK 数据模式':'虚拟测试环境'}}</span><div class="user"><span class="avatar">{{(auth.user?.display_name||auth.user?.username||'A').slice(0,1)}}</span><div><strong>{{auth.user?.display_name||auth.user?.username||'用户'}}</strong><small>{{auth.user?.role||'—'}}</small></div></div><button class="icon-btn" title="退出登录" aria-label="退出登录" @click="logout"><el-icon><SwitchButton/></el-icon></button></div></header>
   <div v-if="isMock" class="mock-banner">MOCK / 独立演示数据，未调用真实后端或引擎。可在设置中切换数据模式。</div>
   <div class="content"><router-view/></div>
   <footer>© 2026 AutoTest · 软件仿真实验室 <span>所有车辆信号为虚拟教学数据</span></footer>
  </main>
 </div>
</template>
