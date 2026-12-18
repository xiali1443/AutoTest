import { defineStore } from 'pinia'
import { api,token } from './api'
import type { User } from './types'
export const useAuth=defineStore('auth',{
 state:()=>({token:token(),user:null as User|null}),
 getters:{loggedIn:s=>!!s.token,canEdit:s=>s.user?.role==='admin'||s.user?.role==='tester',canEditDefect:s=>['admin','tester','developer'].includes(s.user?.role||''),isAdmin:s=>s.user?.role==='admin'},
 actions:{
  async login(username:string,password:string){const r=await api.login(username,password);localStorage.setItem('autotest-token',r.access_token);this.token=r.access_token;this.user=r.user||await api.me()},
  async restore(){if(this.token&&!this.user){try{this.user=await api.me()}catch{this.logout()}}},
  logout(){this.token='';this.user=null;localStorage.removeItem('autotest-token')}
 }
})
