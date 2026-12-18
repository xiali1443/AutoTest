<script setup lang="ts">
import {statusInfo} from '../format'
defineProps<{status:string}>()
</script>
<template><el-tag :type="statusInfo(status).type" effect="light" round><i class="tag-dot"></i>{{statusInfo(status).label}}</el-tag></template>
