<script setup>
import { computed, ref, watch } from 'vue'
import { CalendarDays, Target, Download, ChevronRight } from 'lucide-vue-next'
import { useAppStore, weekdays } from '@/stores/app'
import { api } from '@/api/request'
import WeekChart from '@/components/WeekChart.vue'
const app = useAppStore()
const month = ref(app.date.slice(0, 7))
const dates = ref([])
const days = computed(() => {
  const [year, m] = month.value.split('-').map(Number)
  return new Date(year, m, 0).getDate()
})
const first = computed(() => new Date(month.value + '-01').getUTCDay() || 7)
watch(
  [month, () => app.stats],
  async (_, __, cleanup) => {
    let current = true
    cleanup(() => {
      current = false
    })
    dates.value = []
    if (!month.value) return
    const result = await api.get('/checkins', { month: month.value })
    if (current) dates.value = result.dates
  },
  { immediate: true },
)
async function download() {
  const blob = await api.download('/reports/export', { month: month.value, format: 'csv' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = '学程月报-' + month.value + '.csv'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
</script>
<template>
  <div class="wrap page stack">
    <div class="spread">
      <h1>成长足迹</h1>
      <div class="filters">
        <input type="month" aria-label="统计月份" min="1000-01" max="9998-12" v-model="month" />
        <button class="primary" :disabled="!month" title="汇总所有阶段的月度数据" @click="download">
          <Download />导出月报 CSV
        </button>
      </div>
    </div>
    <div class="columns">
      <div class="stack">
        <WeekChart />
        <section class="glass stack">
          <div class="spread">
            <h2><Target />阶段目标</h2>
            <RouterLink to="/profile" class="link">设置<ChevronRight /></RouterLink>
          </div>
          <div
            v-for="[label, key, value, unit] in [
              ['本周专注', 'weekly_minutes', app.stats.week_focus_min, '分钟'],
              ['累计掌握', 'vocab_goal', app.stats.mastered_words, '词'],
            ]"
            :key="key"
          >
            <div class="spread">
              {{ label }}<b>{{ value }} / {{ app.stats.goal[key] || '未设置' }} {{ unit }}</b>
            </div>
            <progress max="1" :value="app.stats.goal_progress[key + '_rate']" />
          </div>
          <small>月报汇总所选月份内所有阶段的专注与任务记录。</small>
        </section>
      </div>
      <section class="glass stack">
        <div class="spread">
          <h2><CalendarDays />打卡日历</h2>
          <button
            class="soft"
            :disabled="app.checking || app.stats.checked_in_today"
            @click="app.checkIn"
          >
            {{ app.stats.checked_in_today ? '已打卡' : '今日打卡' }}
          </button>
        </div>
        <div class="calendar" v-if="month">
          <small v-for="d in weekdays" :key="d">{{ d }}</small>
          <span
            v-for="d in days"
            :key="d"
            :style="{ gridColumnStart: d === 1 ? first : undefined }"
            :class="{ marked: dates.includes(month + '-' + String(d).padStart(2, '0')) }"
            >{{ d }}</span
          >
        </div>
        <div class="spread">
          <div
            v-for="[name, key] in [
              ['连续打卡', 'current'],
              ['历史最长', 'longest'],
              ['累计打卡', 'total'],
            ]"
            :key="key"
          >
            <small>{{ name }}</small
            ><b>{{ app.stats.streak[key] }} 天</b>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>
