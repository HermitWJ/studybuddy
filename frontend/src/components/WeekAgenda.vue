<script setup>
import { computed, ref, watch } from 'vue'
import { ArrowUpRight, CalendarDays, GraduationCap } from 'lucide-vue-next'
import { useAppStore, weekdays } from '@/stores/app'
import Modal from '@/components/Modal.vue'
import { api } from '@/api/request'
import { courseCalendar, teachingWeek, weekAgenda } from '@/utils/weeks'

const app = useAppStore()
const selected = ref(app.weekday - 1)
const calendar = computed(() => courseCalendar(app.current, app.schedules))
const week = computed(() => teachingWeek(calendar.value, app.date))
const days = computed(() => weekAgenda(calendar.value, app.date, app.schedules))
const editing = ref(false)
const monday = ref('')
function editCalendar() {
  monday.value = app.current.first_monday || ''
  editing.value = true
}
async function saveCalendar() {
  const stage = app.current
  const updated = await api.put('/stages/' + stage.id + '/calendar', { first_monday: monday.value })
  stage.first_monday = updated.first_monday
}
const day = computed(() => days.value[selected.value])
watch(() => app.date, () => { selected.value = app.weekday - 1 })
</script>

<template>
  <section class="glass agenda">
    <div class="spread">
      <h2><GraduationCap />{{ week ? '本周课程 · 第 ' + week + ' 周' : '课程安排' }}</h2>
      <RouterLink class="link" to="/classroom">课表<ArrowUpRight /></RouterLink>
    </div>
    <div v-if="!app.current" class="empty">
      <button class="link" @click="app.stageForm = true">创建学习阶段</button>
    </div>
    <div v-else-if="!calendar" class="empty">
      <span>请先按校历设置第一教学周，查看本周课程。</span>
      <button class="soft" @click="editCalendar">设置第一周</button>
    </div>
    <div v-else class="spread">
      <small v-if="app.date < calendar.start_date">{{ calendar.start_date }} 开始上课</small>
      <small v-else-if="!week">课表已于 {{ calendar.end_date }} 结束</small>
      <small v-else>{{ calendar.end_date ? '课表截至 ' + calendar.end_date : '添加排课后推算结束日' }}</small>
      <button class="link" @click="editCalendar">调整第一周</button>
    </div>
    <Modal v-if="editing" title="设置第一周" :save="saveCalendar" @close="editing = false">
      <label>第一教学周的周一<input type="date" required min="1900-01-01" step="7" v-model="monday" /></label>
      <small>按校历选择第一周的周一。课表结束日取最后一个有课周的周日。</small>
    </Modal>
    <div v-if="week" class="day-strip" role="group" aria-label="选择本周日期">
      <button
        v-for="({ iso, lessons }, index) in days"
        :key="iso"
        :aria-label="iso + '，' + lessons.length + ' 节课'"
        :aria-current="iso === app.date ? 'date' : undefined"
        :aria-pressed="selected === index"
        :class="{ scheduled: lessons.length }"
        @click="selected = index"
      >
        {{ iso === app.date ? '今' : weekdays[index].slice(1) }}
        <b>{{ Number(iso.slice(-2)) }}</b>
      </button>
    </div>
    <div v-if="week" aria-live="polite">
      <div v-for="lesson in day.lessons" :key="lesson.id" class="row">
        <div><b>{{ lesson.start_time }}</b><small>{{ lesson.end_time }}</small></div>
        <div class="item-text">
          <strong>{{ lesson.course_name }}</strong>
          <small>{{ lesson.location }} {{ lesson.teacher }}</small>
        </div>
      </div>
      <div v-if="!day.lessons.length" class="empty">
        <CalendarDays />{{ day.iso === app.date ? '今天' : weekdays[selected] }}没有课程安排
      </div>
    </div>
  </section>
</template>

<style scoped>
.day-strip {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: clamp(2px, 0.45vw, 7px);
  margin: 16px 0;
}
.day-strip button {
  flex-direction: column;
  gap: 1px;
  padding: 8px 0 12px;
  font-size: 12px;
  color: var(--muted);
  position: relative;
  border-radius: 18px;
}
.day-strip b { font-size: 16px; }
.day-strip button:hover { background: var(--wash); }
.day-strip [aria-current] { box-shadow: inset 0 0 0 1px var(--slate); }
.day-strip button[aria-pressed='true'] {
  background: var(--navy);
  color: white;
  box-shadow: 0 4px 12px #06243e25;
}
.day-strip [aria-pressed='true'] b { color: inherit; }
.scheduled::after {
  content: '';
  position: absolute;
  bottom: 6px;
  width: 4px;
  height: 4px;
  background: currentColor;
  border-radius: 100%;
}
.empty { min-height: 110px; }
.row .item-text { border-left: 2px solid var(--slate); padding-left: 12px; }
</style>
