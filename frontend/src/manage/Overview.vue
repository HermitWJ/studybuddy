<script setup>
import { computed, inject, onMounted, onUnmounted, ref, watch } from 'vue'
import { Users, LibraryBig, FileClock, Activity,
  ArrowUpRight, ArrowRight, BookOpen, Files, ListChecks } from 'lucide-vue-next'
import { init, use } from 'echarts/core'
import { LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { types, kinds } from './model'

use([LineChart, GridComponent, TooltipComponent, CanvasRenderer])
defineProps({ stats: Boolean })
const { data, go } = inject('management')
const span = ref(7)
const element = ref()
const drafts = computed(() => data.resources.filter(r => !r.status))
const total = computed(() => data.resources.length)
const cards = computed(() => [
  [Users, '用户总数', data.users.length, data.users.filter(u => u.active).length + ' 个启用', 'users'],
  [LibraryBig, '公共资源', total.value, data.resources.filter(r => r.status === 1).length + ' 个已上架', 'resources'],
  [FileClock, '待发布', drafts.value.length, '查看草稿', 'resources', { status: 0 }],
  [Activity, '操作记录', data.logCount, '查看日志', 'operations'],
])
const colors = ['#103856', '#6998c3', '#bfd6e9']
const counts = computed(() => kinds.map(k => data.resources.filter(r => r.kind === types[kinds.indexOf(k)]).length))
const ring = computed(() => {
  if (!total.value) return colors[2]
  const [a,b] = counts.value
  const end = n => (n * 100 / total.value) + '%'
  return 'conic-gradient(' + colors[0] + ' ' + end(a) + ', ' + colors[1] + ' 0 ' + end(a+b) + ', ' + colors[2] + ' 0)'
})
const recent = computed(() => data.resources.slice(0, 5))
const roles = ['学生','管理员']
const countsByRole = computed(() => ['student','admin'].map(role => data.users.filter(u => u.role === role).length))
const icons = [BookOpen, ListChecks, Files]
let chart, observer
function draw() {
  chart.setOption({
    animationDuration: 390, grid: { top: 15, bottom: 28, left: 32, right: 19 },
    tooltip: { trigger: 'axis', confine:true },
    xAxis: {
      type: 'category', boundaryGap: false, data: data.days.slice(-span.value),
      axisLine: {show:false}, axisTick:{show:false}, axisLabel:{color:'#5b7389',margin:12},
    },
    yAxis: {type:'value', splitNumber:4, axisLabel:{color:'#5b7389'},
      splitLine:{lineStyle:{color:'#dde8f2',type:'dashed'}}},
    series: data.series.map((values,i) => ({
      name: i ? '学习打卡' : '新增注册', type: 'line', smooth:0.32, data:values.slice(-span.value),
      symbol: 'circle', symbolSize:span.value === 7 ? 6 : 0, color:colors[i], lineStyle:{width:2.6},
      areaStyle:{color:{type:'linear', x:0, y:0, x2:0, y2:1,
        colorStops:[{offset:0,color:i ? '#6998c335' : '#477da451'}, {offset:1,color:'#ffffff00'}]}},
    })),
  })
}
watch([span, () => data.series], draw)
onMounted(() => {
  chart = init(element.value)
  draw()
  observer = new ResizeObserver(() => chart.resize())
  observer.observe(element.value)
})
onUnmounted(() => { observer?.disconnect(); chart?.dispose() })
</script>

<template>
  <div class="mg-flow">
    <div class="mg-kpis" v-if="!stats">
      <button v-for="[icon,label,value,note,id,params] in cards" :key="label"
        class="mg-box mg-kpi" @click="go(id,params)">
        <span class="mg-kpi-label"><component :is="icon" />{{ label }}<ArrowUpRight /></span>
        <span class="mg-value">{{ value }}<small>{{ note }}</small></span>
      </button>
    </div>
    <div class="mg-split">
      <section class="mg-box">
        <div class="mg-line"><h2>平台活动趋势</h2>
          <div class="mg-switch">
            <button v-for="n in [7,30]" :key="n" :aria-pressed="span===n" @click="span=n">近 {{ n }} 天</button>
          </div>
        </div>
        <div class="mg-legend"><span>新增注册</span><span>学习打卡</span><small>单位 · 次</small></div>
        <div class="mg-plot" ref="element" role="img" :aria-label="'近' + span + '天新增注册与学习打卡次数'"></div>
      </section>
      <section class="mg-box">
        <div class="mg-line"><h2>资源分布</h2>
          <button class="mg-text" @click="go('resources')">管理<ArrowRight /></button>
        </div>
        <div class="mg-donut" :style="{background:ring}">
          <div><strong>{{ total }}</strong><small>资源总数</small></div></div>
        <div class="mg-keys">
          <button v-for="(k,i) in kinds" :key="k" @click="go('resources',{kind:k})">
            <span :style="{background:colors[i]}"></span>{{ k.slice(2) }} <b>{{ counts[i] }}</b>
          </button>
        </div>
      </section>
    </div>
    <div v-if="!stats" class="mg-split">
      <section class="mg-box">
        <div class="mg-line"><h2>待发布资源</h2>
          <button class="mg-text" @click="go('resources',{status:0})">全部草稿<ArrowRight /></button></div>
        <button class="mg-row" v-for="r in drafts.slice(0,4)" :key="r.id" @click="go('resources',{edit:r.id})">
          <span class="mg-icon"><component :is="icons[types.indexOf(r.kind)]" /></span>
          <strong>{{ r.title }}</strong><small>{{ kinds[types.indexOf(r.kind)] }}</small><span class="mg-pill">草稿</span><ArrowUpRight />
        </button>
        <p v-if="!drafts.length" class="empty">目前没有待发布的资源</p>
      </section>
      <section class="mg-box">
        <div class="mg-line"><h2>最近操作</h2>
          <button class="mg-text" @click="go('operations')">所有日志<ArrowRight /></button></div>
        <div v-for="(row,i) in data.logs.slice(0,4)" :key="i" class="mg-event">
          <div><b>{{ row.actor }}</b> · {{ row.action }}<small>{{ row.target }}</small></div>
          <small>{{ row.time.slice(-5) }}</small>
        </div>
      </section>
    </div>
    <div v-else class="mg-split">
      <section class="mg-box"><h2>最近更新的资源</h2>
        <div v-for="(item,i) in recent" class="mg-row" :key="item.id">
          <small>0{{ i+1 }}</small><strong>{{ item.title }}</strong><b>{{ item.date }}</b>
        </div>
      </section>
      <section class="mg-box"><h2>账号角色分布</h2>
        <div v-for="(level, i) in roles" :key="level" class="mg-level">
          <div class="mg-line">{{ level }}<b>{{ countsByRole[i] }} 人</b></div>
          <progress :max="data.users.length" :value="countsByRole[i]"></progress>
        </div>
        <small>统计只展示汇总结果，不含个人学习记录。</small>
      </section>
    </div>
  </div>
</template>
