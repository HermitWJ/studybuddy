import { computed, ref } from 'vue'
import { focusLength } from '@/utils/focus'
import { defineStore } from 'pinia'
import { api, notify } from '@/api/request'

const calendarDate = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' })
function today() {
  return calendarDate.format(new Date())
}
export const weekdays = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
export const useAppStore = defineStore('app', () => {
  const user = ref({})
  const setting = ref({})
  const stages = ref([])
  const current = computed(
    () => stages.value.find((s) => s.is_current) || stages.value.find((s) => s.status === 'active'),
  )
  const stats = ref({})
  const courses = ref([])
  const tasks = ref([])
  const schedules = ref([])
  const ready = ref(false)
  const failed = ref(false)
  const stageForm = ref(false)
  const checking = ref(false)
  const answering = ref(false)
  const date = ref(today())
  const weekday = computed(() => new Date(date.value).getUTCDay() || 7)
  const displayName = computed(() => user.value.nickname || user.value.username || '')
  let generation = 0

  async function refresh() {
    const id = ++generation
    const data = await Promise.all(
      ['analytics/overview', 'courses', 'tasks', 'schedules'].map((p) => api.get('/' + p)),
    )
    if (id !== generation) return
    ;[stats.value, courses.value, tasks.value, schedules.value] = data
  }

  async function load() {
    failed.value = false
    ready.value = false
    try {
      const profile = await api.get('/users/me')
      if (profile.user.role === 'admin') {
        window.location.replace('/manage')
        return
      }
      const list = await api.get('/stages')
      user.value = profile.user
      minutes.value = focusLength(localStorage.getItem('sp_minutes_' + user.value.id))
      setting.value = profile.setting
      stages.value = list
      await Promise.all([refresh(), restoreFocus()])
      ready.value = true
    } catch {
      failed.value = true
    }
  }
  async function switchStage(id) {
    if (+id === current.value?.id) return
    await api.post('/stages/' + id + '/activate')
    await load()
  }
  async function checkIn() {
    if (!current.value) {
      stageForm.value = true
      return
    }
    if (checking.value || stats.value.checked_in_today) return
    checking.value = true
    try {
      await api.post('/checkins', {})
      notify('今日打卡成功')
    } catch (e) {
      if (e.code !== 40904) throw e
    } finally {
      checking.value = false
    }
    await refresh()
  }

  const session = ref(null)
  const minutes = ref(25)
  const selected = ref(null)
  const now = ref(Date.now())
  const busy = ref(false)
  const paused = computed(() => session.value?.status === 'paused')
  const elapsed = computed(() => {
    const s = session.value
    if (!s) return 0
    return s.accumulated + (paused.value ? 0 : Math.max(0, now.value - s.since))
  })
  const left = computed(() => Math.max(0, minutes.value * 60 - Math.floor(elapsed.value / 1000)))
  const clock = computed(() =>
    [Math.floor(left.value / 60), left.value % 60].map((n) => String(n).padStart(2, '0')).join(':'),
  )
  function cacheSession() {
    localStorage.setItem('sp_focus_' + user.value.id, JSON.stringify(session.value))
  }
  async function restoreFocus() {
    let active
    const list = stages.value.filter((s) => s.status === 'active')
    for (const stage of list) {
      const rows = await Promise.all(
        ['running', 'paused'].map((status) =>
          api.get('/focus-sessions', { status, stage_id: stage.id }),
        ),
      )
      active = rows.flat()[0]
      if (active) break
    }
    selected.value = active?.task_id || null
    if (!active) {
      session.value = null
      cacheSession()
      return
    }
    let cached
    try {
      cached = JSON.parse(localStorage.getItem('sp_focus_' + user.value.id))
    } catch {
      localStorage.removeItem('sp_focus_' + user.value.id)
    }
    const valid = cached?.id === active.id && cached.status === active.status
    minutes.value = valid ? focusLength(cached.minutes) : 25
    const start = Date.parse(active.start_time.replace(' ', 'T') + '+08:00')
    session.value = {
      ...active,
      minutes: minutes.value,
      since: valid ? cached.since : start,
      accumulated: valid ? cached.accumulated : 0,
    }
  }
  async function focus(action, taskId = selected.value) {
    if (busy.value) return
    if (!current.value) {
      stageForm.value = true
      return
    }
    const s = session.value
    if (action === 'start' && s) return
    busy.value = true
    try {
      if (action === 'start') {
        const row = await api.post('/focus-sessions', { task_id: taskId })
        selected.value = taskId
        session.value = { ...row, since: Date.now(), minutes: minutes.value, accumulated: 0 }
      } else if (s) {
        const base = '/focus-sessions/' + s.id
        if (['resume', 'pause'].includes(action)) {
          const updated = await api.patch(base + '/pause', { action })
          session.value = { ...s, status: updated.status, accumulated: elapsed.value, since: Date.now() }
        } else {
          const abandon = action === 'abandon'
          const result = await api.patch(base + '/finish', {
            abandon,
            duration_min: Math.min(minutes.value, Math.floor(elapsed.value / 60000)),
          })
          session.value = null
          selected.value = null
          notify(abandon ? '已放弃本次专注' : '专注结束，已记录 ' + result.duration_min + ' 分钟')
          await refresh()
        }
      }
      cacheSession()
    } catch (e) {
      if (e.code === 40001) await restoreFocus()
      throw e
    } finally {
      busy.value = false
    }
  }
  function tick() {
    now.value = Date.now()
    if (today() !== date.value) {
      date.value = today()
      if (ready.value) refresh().catch(() => {})
    }
  }
  return {
    user,
    setting,
    stages,
    current,
    stats,
    courses,
    tasks,
    schedules,
    ready,
    failed,
    stageForm,
    checking,
    answering,
    date,
    weekday,
    displayName,
    load,
    refresh,
    switchStage,
    checkIn,
    session,
    minutes,
    selected,
    busy,
    paused,
    clock,
    left,
    focus,
    tick,
  }
})
