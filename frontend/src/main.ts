import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createRouter,createWebHashHistory } from 'vue-router'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'
import './style.css'
import App from './App.vue'
import { useAuth } from './auth'
import Dashboard from './views/Dashboard.vue'
import Cases from './views/Cases.vue'
import Runs from './views/Runs.vue'
import Monitor from './views/Monitor.vue'
import Reports from './views/Reports.vue'
import Defects from './views/Defects.vue'
import Devices from './views/Devices.vue'
import Settings from './views/Settings.vue'
import Login from './views/Login.vue'
const pinia=createPinia()
const router=createRouter({history:createWebHashHistory(),routes:[
 {path:'/',redirect:'/dashboard'},{path:'/login',component:Login,meta:{public:true,title:'登录'}},
 {path:'/dashboard',component:Dashboard,meta:{title:'测试工作台'}},
 {path:'/cases',component:Cases,meta:{title:'测试用例'}},{path:'/runs',component:Runs,meta:{title:'测试任务'}},
 {path:'/monitor',component:Monitor,meta:{title:'车辆监控中心'}},{path:'/reports',component:Reports,meta:{title:'测试报告'}},
 {path:'/defects',component:Defects,meta:{title:'缺陷管理'}},{path:'/devices',component:Devices,meta:{title:'设备管理'}},
 {path:'/settings',component:Settings,meta:{title:'系统设置'}},{path:'/:pathMatch(.*)*',redirect:'/dashboard'}
]})
router.beforeEach(async to=>{const auth=useAuth(pinia);await auth.restore();if(!to.meta.public&&!auth.loggedIn)return{path:'/login',query:{redirect:to.fullPath}};if(to.path==='/login'&&auth.loggedIn)return '/dashboard'})
window.addEventListener('autotest-session-expired',()=>{useAuth(pinia).logout();router.push('/login')})
createApp(App).use(pinia).use(router).use(ElementPlus,{locale:zhCn}).mount('#app')
