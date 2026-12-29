// 周次表达式解析（支持 "1,3-12"、"2,12"，中文逗号自动归一）
export function parseWeekSet(expr) {
  const result = new Set()
  if (!expr) return result
  const parts = String(expr).replace(/，/g, ',').replace(/[—–]/g, '-').replace(/\s+/g, '').split(',')
  for (const part of parts) {
    if (!part) continue
    if (part.includes('-')) {
      const [a, b] = part.split('-').map(Number)
      if (Number.isInteger(a) && Number.isInteger(b) && a >= 1 && b >= a && b <= 60) {
        for (let n = a; n <= b; n++) result.add(n)
      }
    } else {
      const n = Number(part)
      if (Number.isInteger(n) && n >= 1 && n <= 60) result.add(n)
    }
  }
  return result
}

export function inWeek(item, week) {
  const w = Number(week)
  if (!week || Number.isNaN(w)) return true
  if (item.weeks) {
    const set = parseWeekSet(item.weeks)
    if (set.size) return set.has(w)
  }
  return item.week_start <= w && item.week_end >= w
}

export function formatWeekRange(item) {
  if (item.weeks) return `${item.weeks} 周`
  return `${item.week_start}–${item.week_end} 周`
}

const DAY = 86400000
const weekdayIndex = (iso) => (new Date(iso).getUTCDay() + 6) % 7

// 不用旧阶段的起止日期猜测校历。课表变动时重新计算最后一周。
export function courseCalendar(stage, schedules) {
  const start = stage?.first_monday
  if (!start || weekdayIndex(start) !== 0) return null
  let last = 0
  for (const row of schedules) {
    const weeks = parseWeekSet(row.weeks)
    const end = weeks.size ? Math.max(...weeks) : Number(row.week_end)
    if (Number.isInteger(end) && end <= 60) last = Math.max(last, end)
  }
  const end = last ? new Date(Date.parse(start) + (last * 7 - 1) * DAY).toISOString().slice(0, 10) : null
  return { start_date: start, end_date: end }
}

// ISO 日期仅作为日历日处理，避免设备时区或夏令时改变星期。
export function teachingWeek(stage, date) {
  const start = stage?.start_date
  if (!start || date < start || (stage.end_date && date > stage.end_date)) return null
  const days = (Date.parse(date) - Date.parse(start)) / DAY
  if (!Number.isFinite(days)) return null
  return Math.floor((days + weekdayIndex(start)) / 7) + 1
}

export function weekAgenda(stage, date, schedules = []) {
  const monday = Date.parse(date) - weekdayIndex(date) * DAY
  return Array.from({ length: 7 }, (_, index) => {
    const iso = new Date(monday + index * DAY).toISOString().slice(0, 10)
    const week = teachingWeek(stage, iso)
    const lessons = schedules.filter((item) => {
      return week !== null && item.weekday === index + 1 && inWeek(item, week)
    })
    return { iso, week, lessons }
  })
}

// 手选教学周只看排课周次，学习阶段的日期范围仅用于日历视图。
export function lessonsForWeek(week, schedules) {
  return week ? schedules.filter((row) => inWeek(row, week)) : schedules
}
