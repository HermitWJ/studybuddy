<script setup>
import { ref, onMounted, onUnmounted, watch } from 'vue'
import { init, use } from 'echarts/core'
import { LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { ChartSpline } from 'lucide-vue-next'
import { useAppStore, weekdays } from '@/stores/app'
use([LineChart, GridComponent, TooltipComponent, CanvasRenderer])
const app = useAppStore()
const element = ref()
let chart, observer
function draw() {
  chart?.setOption({
    grid: { top: 15, left: 35, right: 16, bottom: 30 },
    tooltip: { trigger: 'axis', valueFormatter: (value) => value + ' 分钟' },
    xAxis: {
      type: 'category',
      data: weekdays,
      boundaryGap: false,
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { color: '#536c82', interval: 0 },
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      splitNumber: 3,
      splitLine: { lineStyle: { color: '#e1eaf2', type: 'dashed' } },
    },
    series: [
      {
        name: '专注',
        type: 'line',
        smooth: 0.32,
        symbol: 'circle',
        symbolSize: 7,
        data: Object.values(app.stats.focus_by_day || {}),
        color: '#487ba7',
        areaStyle: {
          color: {
            type: 'linear',
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [
              { offset: 0, color: 'rgba(105,152,195,.5)' },
              { offset: 1, color: 'rgba(105,152,195,.02)' },
            ],
          },
        },
      },
    ],
  })
}
onMounted(() => {
  chart = init(element.value)
  observer = new ResizeObserver(() => chart.resize())
  observer.observe(element.value)
  draw()
})
watch(() => app.stats, draw)
onUnmounted(() => {
  observer?.disconnect()
  chart?.dispose()
})
</script>
<template>
  <section class="glass">
    <div class="spread">
      <h2><ChartSpline />本周专注</h2>
      <span>共 {{ app.stats.week_focus_min }} 分钟</span>
    </div>
    <div
      ref="element"
      class="chart"
      role="img"
      :aria-label="
        Object.values(app.stats.focus_by_day)
          .map((v, i) => weekdays[i] + v + '分钟')
          .join('，')
      "
    ></div>
  </section>
</template>
