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
