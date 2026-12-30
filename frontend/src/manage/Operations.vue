<script setup>
import { computed, inject, ref } from 'vue'
import { RefreshCw, ArrowUpRight, Database, HardDrive, FolderCheck } from 'lucide-vue-next'
import { matching } from './model'
const { data, health, checking, refresh } = inject('management')
const names = ['操作日志','AI 调用','AI 异常记录']
const tab = ref(0)
const q = ref('')
const checks = computed(() => {
  const live = health.value
  return [
    [Database,'数据库连接', live ? live.db ? '正常' : '异常' : '未知'],
    [FolderCheck,'媒体目录',live ? live.media_writable ? '可写' : '不可写' : '未知'],
    [HardDrive,'磁盘使用率', Number.isFinite(live?.disk_usage) ? (live.disk_usage*100).toFixed(1)+'%' : '未知'],
  ]
})
const header = [
  ['操作人','操作类型','操作对象','时间'],
  ['用户','功能','模型','Token','耗时','结果','时间'],
  ['来源','事件','影响范围','时间'],
]
const rows = computed(() => {
  const records = [
    data.logs.map(r => [r.actor,r.action,r.target,r.time]),
    data.calls,
    data.calls.filter(r=>r[5]!=='成功').map(r=>['AI 服务',r[5],r[1],r[6]]),
  ][tab.value]
  return matching(records,q.value,header[tab.value].map((_,i)=>i))
})
</script>
<template>
  <div class="mg-flow">
    <section class="mg-box">
      <div class="mg-line"><h2>实时服务检测</h2>
        <button class="mg-text" :disabled="checking" @click="refresh"><RefreshCw />{{ checking?'检测中':'重新检测' }}</button>
      </div>
      <div class="mg-health-list">
        <div v-for="[icon,label,value] in checks" :key="label" class="mg-line">
          <component :is="icon" />{{ label }}<b :class="{danger:['异常','不可写'].includes(value)}">{{ value }}</b>
        </div>
      </div>
    </section>
    <section class="mg-box">
      <div class="mg-line">
        <div class="mg-switch">
          <button v-for="(name,i) in names" :key="name" :aria-pressed="i===tab" @click="tab=i;q=''">{{ name }}</button>
        </div>
        <div class="mg-tools">
          <input v-model="q" type="search" placeholder="筛选最近 100 条记录" />
          <a :href="tab===0 ? '/admin/common/syslog/' : '/admin/ai/aicalllog/'"
            target="_blank" rel="noopener" class="mg-text">
            原始日志<ArrowUpRight /></a>
        </div>
      </div>
      <table>
        <thead><tr><th v-for="h in header[tab]" :key="h">{{ h }}</th></tr></thead>
        <tbody><tr v-for="(r,i) in rows" :key="i">
          <td v-for="(v,j) in r" :key="j" :class="{danger:v==='请求超时'}">{{ v }}</td>
        </tr></tbody>
      </table>
      <p class="empty" v-if="!rows.length">没有匹配的记录</p>
    </section>
  </div>
</template>
