import test from 'node:test'
import assert from 'node:assert/strict'
import { isAdmin, matching, types, kinds, levels, codes, labConnection } from '../src/manage/model.js'
import { scenarios, compareLookup, checkSample } from '../src/manage/experiments.js'

test('仅后端返回的管理员角色显示管理内容', () => {
  assert.equal(isAdmin({role:'admin'}), true)
  for (const user of [undefined, null, {}, {role:'student'}, {role:'superuser'}]) assert.equal(isAdmin(user), false)
})
test('账号匹配忽略大小写和首尾空格，未知项返回空', () => {
  const users = [{id:1001, username:'sp_1001', name:'学生'}]
  assert.equal(matching(users,' SP_1001 ',['username'])[0].id,1001)
  assert.equal(matching(users,'nobody',['name']).length,0)
})
test('后台资源和学段代码与管理页面标签逐项对应', () => {
  assert.deepEqual(Object.fromEntries(types.map((k,i)=>[k,kinds[i]])),
    {book:'公共词书', question:'公共题库', file:'公共课件'})
  assert.deepEqual(Object.fromEntries(codes.map((k,i)=>[k,levels[i]])),
    {college:'大学', high:'高中', middle:'初中'})
})
test('主键重复、引用缺失与上架答案为空分别报告', () => {
  const record = {id:1,status:1,answer:'A'}
  const valid = (rows, links) => checkSample(rows,links).map(r=>r[2])
  assert.deepEqual(valid([record],[1]),[true,true,true])
  assert.deepEqual(valid([record,record],[1]),[false,true,true])
  assert.deepEqual(valid([record],[2]),[true,false,true])
  assert.deepEqual(valid([{...record,answer:' '}],[1]),[true,true,false])
})
test('三种查找规模中顺序和二分都定位到末尾题号', () => {
  for (const n of [100,10000,100000]) {
    const result=compareLookup(n)
    assert.equal(result.target,2*n)
    assert.equal(result.scan,n)
    assert.equal(result.binary, Math.floor(Math.log2(n))+1)
  }
})
test('五类并发案例都有两条可对照的执行路径', () => {
  assert.equal(scenarios.length,5)
  for (const s of scenarios) {
    assert.equal(s.modes.length,2)
    assert.notEqual(s.conclusions[0],s.conclusions[1])
    assert.ok(s.steps.some(([,a,b])=> b && b!==a))
  }
})

test('实验室按后端连接选择模式，只有本机 SQLite 预览提供跳转', () => {
  const local = { hostname: '127.0.0.1', port: '5173' }
  assert.equal(labConnection('sqlite', local).link, 'http://127.0.0.1:5174/manage?view=lab')
  assert.equal(labConnection('sqlite', { ...local, hostname: 'localhost' }).sqlite, true)
  assert.equal(labConnection('sqlite', { ...local, hostname: 'example.org' }).link, '')
  assert.equal(labConnection('sqlite', { ...local, port: '5174' }).link, '')
  assert.equal(labConnection('mysql', local).label, '已连接 MySQL')
  for (const vendor of ['mysql', undefined]) {
    assert.equal(labConnection(vendor, local).sqlite, false)
    assert.equal(labConnection(vendor, local).link, '')
  }
})
