import test from 'node:test'
import assert from 'node:assert/strict'
import { focusLength } from '../src/utils/focus.js'

test('聚焦时长接受整分钟和本机保存值', () => {
  for (const n of [1, 15, 25, 37, 45, 180]) assert.equal(focusLength(String(n)), n)
})
test('非法时长不能进入倒计时', () => {
  for (const n of [0, -1, 181, null, '', 1.2, 'x']) assert.equal(focusLength(n), 25)
})
