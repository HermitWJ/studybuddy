<script setup>
import { computed } from 'vue'
import {
  CalendarDays,
  CalendarCheck,
  Check,
  Plus,
  ArrowUpRight,
  ListTodo,
  CircleCheckBig,
  Clock3,
  BookOpen,
  GraduationCap,
} from 'lucide-vue-next'
import { useAppStore } from '@/stores/app'
import Focus from '@/components/Focus.vue'
import TaskList from '@/components/TaskList.vue'
import WeekChart from '@/components/WeekChart.vue'
const app = useAppStore()
const hour = Number(new Date().toLocaleString('en-GB', { hour: '2-digit', timeZone: 'Asia/Shanghai' }))
const greeting = hour < 6 ? '凌晨好' : hour < 12 ? '早上好' : hour < 18 ? '下午好' : '晚上好'
const metrics = computed(() => [
  [ListTodo, '待办任务', app.stats.today_todo, '项', '/plan'],
  [CircleCheckBig, '今日完成', app.stats.today_done, '项', '/plan'],
  [Clock3, '今日专注', app.stats.today_focus_min, '分钟', '/growth'],
  [BookOpen, '已掌握单词', app.stats.mastered_words, '词', '/practice'],
])
const lessons = computed(() =>
  app.schedules.filter((s) => {
    const start = app.current?.start_date
    if (s.weekday !== app.weekday) return false
    if (!start) return true
    const week =
      Math.floor(
        ((Date.parse(app.date) - Date.parse(start)) / 86400000 +
          (new Date(start).getUTCDay() || 7) -
          1) /
          7,
      ) + 1
    return (
      week >= s.week_start &&
      week <= s.week_end &&
      app.date >= start &&
      (!app.current.end_date || app.date <= app.current.end_date)
    )
  }),
)
</script>
<template>
  <div class="hero">
    <div class="wrap greeting">
      <div class="inline">
        <CalendarDays />{{
          new Date(app.date).toLocaleDateString('zh-CN', {
            year: 'numeric',
            month: 'long',
            day: 'numeric',
            weekday: 'long',
            timeZone: 'UTC',
          })
        }}
      </div>
      <h1>{{ greeting }}，{{ app.displayName }}</h1>
      <div v-if="app.current" class="inline">
        <button
          class="primary"
          @click="app.checkIn"
          :disabled="app.checking || app.stats.checked_in_today"
        >
          <Check v-if="app.stats.checked_in_today" /><CalendarCheck v-else />{{
            app.stats.checked_in_today ? '今日已打卡' : '今日打卡'
          }}
        </button>
        <span>连续打卡 {{ app.stats.streak.current }} 天</span>
      </div>
      <button v-else class="primary" @click="app.stageForm = true"><Plus />创建学习阶段</button>
    </div>
  </div>
  <div class="wrap home stack">
    <section class="glass metrics">
      <RouterLink v-for="[icon, label, value, unit, path] in metrics" :key="label" :to="path">
        <i><component :is="icon" /></i>
        <div>
          <small>{{ label }}</small
          ><strong>{{ value }}</strong> {{ unit }}
        </div>
      </RouterLink>
    </section>
    <div class="columns"><TaskList compact /><Focus /></div>
    <div class="columns">
      <WeekChart />
      <section class="glass">
        <div class="spread">
          <h2><GraduationCap />今日课程</h2>
          <RouterLink class="link" to="/classroom">课表<ArrowUpRight /></RouterLink>
        </div>
        <div v-for="l in lessons" :key="l.id" class="row">
          <b>{{ l.start_time }}</b>
          <div class="item-text">
            {{ l.course_name }}<small>{{ l.location }} {{ l.teacher }}</small>
          </div>
        </div>
        <div v-if="!lessons.length" class="empty"><CalendarDays />今天没有课程安排</div>
      </section>
    </div>
  </div>
</template>
