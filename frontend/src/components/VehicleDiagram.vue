<script setup lang="ts">
import type {Telemetry} from '../types'
defineProps<{data?:Telemetry}>()
</script>
<template>
<div class="vehicle-diagram">
  <svg viewBox="0 0 380 340" role="img" aria-label="虚拟车辆四门与电池状态示意图">
  <defs><linearGradient id="body" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#28485f"/><stop offset=".55" stop-color="#142a3c"/><stop offset="1" stop-color="#101f30"/></linearGradient><linearGradient id="glass" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#41738c"/><stop offset="1" stop-color="#19334c"/></linearGradient><linearGradient id="battery" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#20c69e"/><stop offset="1" stop-color="#198976"/></linearGradient><pattern id="dots" width="14" height="14" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".7" fill="#6397b0" opacity=".23"/></pattern><filter id="soft"><feGaussianBlur stdDeviation="3"/></filter></defs>
  <rect x="0" y="0" width="380" height="340" fill="url(#dots)"/>
  <g fill="none" stroke="#355269"><ellipse cx="190" cy="171" rx="116" ry="156" opacity=".35"/><ellipse cx="190" cy="171" rx="126" ry="167" stroke-dasharray="3 6" opacity=".3"/><path d="M190 8v324M35 170h310" stroke-dasharray="4 8" opacity=".25"/></g>
  <g fill="#527387" font-size="9" font-family="monospace"><text x="8" y="15">BODY / TOP VIEW</text><text x="274" y="15">VIRTUAL ECU</text><text x="8" y="332">SIMULATION ONLY</text></g>
  <g fill="#091622" stroke="#395569" stroke-width="1.5"><rect x="112" y="75" width="22" height="45" rx="5"/><rect x="246" y="75" width="22" height="45" rx="5"/><rect x="112" y="236" width="22" height="45" rx="5"/><rect x="246" y="236" width="22" height="45" rx="5"/></g>
  <path d="M151 26 Q190 12 229 26 Q249 38 252 68 L258 247 Q258 284 231 304 Q190 316 149 304 Q122 284 122 247 L128 68 Q131 38 151 26Z" fill="url(#body)" stroke="#79a9bf" stroke-width="1.4"/>
  <path d="M147 53 Q190 35 233 53 L241 101 Q190 87 139 101Z" fill="url(#glass)" stroke="#5b8da6" stroke-width="1.2"/>
  <path d="M139 110 L241 110 L239 236 L141 236Z" fill="#122737" stroke="#4f758c" stroke-width="1.1"/>
  <path d="M143 245 Q190 258 237 245 L230 281 Q190 295 150 281Z" fill="url(#glass)" stroke="#5b8da6" stroke-width="1.2"/>
  <path d="M143 33Q151 24 169 23M237 33Q229 24 211 23" stroke="#8bf5e2" stroke-width="3" stroke-linecap="round"/>
  <path d="M143 300l24 8M237 300l-24 8" stroke="#f37168" stroke-width="3" stroke-linecap="round"/>
  <g fill="#294052" stroke="#5e8da2" stroke-width="1" :class="{doorOpen:data?.doors?.front_left}"><path d="M126 117 139 111v68l-14 2Z"/><path d="M127 126 137 119v47l-10 2Z" fill="#416a82"/></g>
  <g fill="#294052" stroke="#5e8da2" stroke-width="1" :class="{doorOpen:data?.doors?.front_right}"><path d="M254 117 241 111v68l14 2Z"/><path d="M253 126 243 119v47l10 2Z" fill="#416a82"/></g>
  <g fill="#294052" stroke="#5e8da2" stroke-width="1" :class="{doorOpen:data?.doors?.rear_left}"><path d="M125 188 139 187l2 48-15 13Z"/><path d="M128 191 137 191l1 36-10 7Z" fill="#416a82"/></g>
  <g fill="#294052" stroke="#5e8da2" stroke-width="1" :class="{doorOpen:data?.doors?.rear_right}"><path d="M255 188 241 187l-2 48 15 13Z"/><path d="M252 191 243 191l-1 36 10 7Z" fill="#416a82"/></g>
  <rect x="155" y="128" width="70" height="91" rx="6" fill="#101f2e" stroke="#335369"/>
  <g v-for="i in 5" :key="i"><rect x="164" :y="136+(i-1)*15" width="52" height="12" rx="2" :fill="(data?.soc_pct??0) >= (6-i)*20?'url(#battery)':'#243949'" stroke="#416d77" stroke-width=".5"/></g>
  <text x="190" y="173" text-anchor="middle" font-family="monospace" font-size="14" font-weight="bold" fill="#eafef8">{{data?Math.round(data.soc_pct)+'%':'—'}}</text>
  <g stroke="#6ba8b8" stroke-width=".9" fill="none"><path d="M126 140H90L64 108H16"/><path d="M254 140h36l26-32h48"/><path d="M126 208H90l-26 32H16"/><path d="M254 208h36l26 32h48"/></g>
  <g font-size="10" font-family="monospace" :fill="data?.doors?.front_left===undefined?'#718fa1':data.doors.front_left?'#ff8b75':'#61c8ad'"><circle cx="126" cy="140" r="3" :fill="data?.doors?.front_left===undefined?'#718fa1':data.doors.front_left?'#ff8b75':'#61c8ad'"/><text x="16" y="102">FL / {{data?.doors?.front_left===undefined?'—':data.doors.front_left?'OPEN':'CLOSED'}}</text></g>
  <g font-size="10" font-family="monospace" :fill="data?.doors?.front_right===undefined?'#718fa1':data.doors.front_right?'#ff8b75':'#61c8ad'"><circle cx="254" cy="140" r="3" :fill="data?.doors?.front_right===undefined?'#718fa1':data.doors.front_right?'#ff8b75':'#61c8ad'"/><text x="364" y="102" text-anchor="end">FR / {{data?.doors?.front_right===undefined?'—':data.doors.front_right?'OPEN':'CLOSED'}}</text></g>
  <g font-size="10" font-family="monospace" :fill="data?.doors?.rear_left===undefined?'#718fa1':data.doors.rear_left?'#ff8b75':'#61c8ad'"><circle cx="126" cy="208" r="3" :fill="data?.doors?.rear_left===undefined?'#718fa1':data.doors.rear_left?'#ff8b75':'#61c8ad'"/><text x="16" y="254">RL / {{data?.doors?.rear_left===undefined?'—':data.doors.rear_left?'OPEN':'CLOSED'}}</text></g>
  <g font-size="10" font-family="monospace" :fill="data?.doors?.rear_right===undefined?'#718fa1':data.doors.rear_right?'#ff8b75':'#61c8ad'"><circle cx="254" cy="208" r="3" :fill="data?.doors?.rear_right===undefined?'#718fa1':data.doors.rear_right?'#ff8b75':'#61c8ad'"/><text x="364" y="254" text-anchor="end">RR / {{data?.doors?.rear_right===undefined?'—':data.doors.rear_right?'OPEN':'CLOSED'}}</text></g>
  </svg>
</div>
</template>
<style scoped>.doorOpen{fill:#7f382e;stroke:#ff9277}.vehicle-diagram{max-width:390px;margin:auto}.vehicle-diagram svg{display:block;width:100%;height:100%}</style>
