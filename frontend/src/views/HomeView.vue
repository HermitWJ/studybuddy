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
  Target,
} from 'lucide-vue-next'
import { useAppStore } from '@/stores/app'
import WeekAgenda from '@/components/WeekAgenda.vue'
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
const target = computed(() => app.stats.goal?.weekly_minutes || 0)
const progress = computed(() =>
  target.value ? Math.min(100, Math.floor(100 * app.stats.week_focus_min / target.value)) : 0,
)
</script>
<template>
  <div class="hero">
    <div class="wrap hero-inner">
      <div class="greeting">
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
      <RouterLink v-if="app.current" class="goal-glance glass" :to="target ? '/growth' : '/profile'">
        <span class="goal-orbit" :style="{ '--progress': progress + '%' }">
          <strong v-if="target">{{ progress }}%</strong>
          <Target v-else />
        </span>
        <span>
          <b>本周专注</b>
          <small>{{ app.stats.week_focus_min }}{{ target ? ' / ' + target : '' }} 分钟</small>
          <small v-if="!target" class="goal-action">设置每周目标</small>
        </span>
        <ArrowUpRight />
      </RouterLink>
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
      <WeekAgenda />
    </div>
  </div>
</template>
