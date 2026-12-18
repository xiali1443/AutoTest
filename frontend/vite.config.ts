import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
export default defineConfig(({mode}) => {
 const env=loadEnv(mode,'.','')
 return {
  plugins:[vue()],
  server:{port:5173,proxy:{'/api':{target:env.VITE_PROXY_TARGET || 'http://127.0.0.1:8000',changeOrigin:true,ws:true}}},
  build:{rollupOptions:{output:{manualChunks:{vendor:['vue','vue-router','pinia','axios'],charts:['echarts']}}}}
 }
})
