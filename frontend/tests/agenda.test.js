import { test } from 'node:test'
import assert from 'node:assert/strict'
import { courseCalendar, inWeek, lessonsForWeek, parseWeekSet, teachingWeek, weekAgenda } from '../src/utils/weeks.js'

const stage = { start_date: '2026-12-30', end_date: '2027-01-18' }
const course = { weekday: 1, week_start: 1, week_end: 5, weeks: '1,3-5' }
const monday = (date, term = stage) => weekAgenda(term, date, [course])[0].lessons

test('按第一周周一和实际排课推算跨年结束日，增删排课后重新计算', () => {
  const term = { ...stage, first_monday: '2026-12-28' }
  const rows = [{ ...course, weeks: '1,3', week_end: 16 }]
  const calendar = courseCalendar(term, rows)
  assert.equal(calendar.end_date, '2027-01-17')
  assert.equal(teachingWeek(calendar, '2026-12-27'), null)
  assert.equal(teachingWeek(calendar, '2027-01-04'), 2)
  assert.equal(teachingWeek(calendar, '2027-01-17'), 3)
  assert.equal(teachingWeek(calendar, '2027-01-18'), null)
  assert.equal(courseCalendar(term, [...rows, {week_end: 4}]).end_date, '2027-01-24')
  assert.equal(courseCalendar(term, []).end_date, null)
})

test('周三开学，首周不补排开学前的课', () => {
  assert.equal(teachingWeek(stage, stage.start_date), 1)
  assert.deepEqual(monday('2027-01-02'), [])
})
test('跨年按周一切换，隔周课不在第二周出现', () => {
  assert.equal(teachingWeek(stage, '2027-01-04'), 2)
  assert.deepEqual(monday('2027-01-04'), [])
  assert.deepEqual(monday('2027-01-11'), [course])
})
test('学期末日包含，结束后不显示', () => {
  assert.deepEqual(monday(stage.end_date), [course])
  assert.deepEqual(monday('2027-01-25'), [])
})
test('缺失阶段和空课表没有课程', () => {
  assert.deepEqual(monday('2027-01-04', null), [])
  assert.equal(weekAgenda(stage, '2027-01-11').flatMap(d => d.lessons).length, 0)
})
test('未确认教学周时不猜测旧阶段的课程', () => {
  assert.equal(courseCalendar(stage, [course]), null)
  assert.deepEqual(monday('2027-01-04', {}), [])
  assert.deepEqual(monday('2027-01-04', { end_date: '2026-12-31' }), [])
})
test('兼容旧区间、中文分隔符与六十周上限', () => {
  assert.equal(inWeek({ ...course, weeks: null }, 5), true)
  assert.equal(inWeek({ ...course, weeks: '' }, 6), false)
  assert.deepEqual(Array.from(parseWeekSet('0，1，3–4，60，61')), [1, 3, 4, 60])
})
test('周日属于前六天所在周，顺序与输入保持不变', () => {
  const rows = Object.freeze([{ ...course, weekday: 7 }, course])
  const days = weekAgenda(stage, '2027-01-17', rows)
  assert.equal(days[0].iso, '2027-01-11')
  assert.equal(days[6].iso, '2027-01-17')
  assert.deepEqual(days[6].lessons, [rows[0]])
})

test('手选周次按排课表达式筛选，全部周次保留完整排课', () => {
  const rows = [course, { ...course, weekday: 3 }]
  assert.deepEqual(lessonsForWeek('', rows), rows)
  assert.deepEqual(lessonsForWeek(1, rows), rows)
  assert.deepEqual(lessonsForWeek(2, rows), [])
  assert.deepEqual(lessonsForWeek(4, rows), rows)
})

test('导入的连续周次和手动排课在各自起止周内可见', () => {
  const imported = { weekday: 2, weeks: '1-10', week_start: 1, week_end: 10 }
  const manual = { weekday: 4, week_start: 3, week_end: 5 }
  const rows = [imported, manual]
  for (let week = 1; week <= 10; week++) {
    assert.deepEqual(lessonsForWeek(week, rows), week >= 3 && week <= 5 ? rows : [imported])
  }
  assert.deepEqual(lessonsForWeek(11, rows), [])
})
