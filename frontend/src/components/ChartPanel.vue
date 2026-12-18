<script setup lang="ts">
import {ref,onMounted,onBeforeUnmount,watch} from 'vue'
import * as echarts from 'echarts/core'
import {LineChart,BarChart,PieChart,GaugeChart} from 'echarts/charts'
import {GridComponent,TooltipComponent,LegendComponent,DatasetComponent,TitleComponent} from 'echarts/components'
import {CanvasRenderer} from 'echarts/renderers'
import type {EChartsCoreOption,EChartsType} from 'echarts/core'
echarts.use([LineChart,BarChart,PieChart,GaugeChart,GridComponent,TooltipComponent,LegendComponent,DatasetComponent,TitleComponent,CanvasRenderer])
const props=withDefaults(defineProps<{option:EChartsCoreOption;height?:string}>(),{height:'260px'})
const el=ref<HTMLDivElement>();let chart:EChartsType|undefined;let observer:ResizeObserver|undefined
onMounted(()=>{if(!el.value)return;chart=echarts.init(el.value);chart.setOption(props.option);observer=new ResizeObserver(()=>chart?.resize());observer.observe(el.value)})
watch(()=>props.option,o=>chart?.setOption(o,true),{deep:true})
onBeforeUnmount(()=>{observer?.disconnect();chart?.dispose()})
</script>
<template><div ref="el" role="img" aria-label="数据图表" :style="{height,width:'100%'}"/></template>
