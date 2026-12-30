// 教学时间线，仅表达给定事务顺序下的读写结果，不连接数据库。
export const scenarios = [
  {
    title:'丢失修改', modes:['直接覆盖','版本校验'],
    steps:[
      ['甲','读取答案 A，版本 1'], ['乙','读取答案 A，版本 1'],
      ['甲','将答案改为 B，提交版本 2'], ['乙','按旧值编辑为 C，提交成功','更新要求版本 1，实际为 2，拒绝覆盖'],
    ],
    conclusions:['答案变为 C，甲的更新被覆盖。','保留答案 B，乙应重新读取并确认修改。'],
  },
  {
    title:'脏读', modes:['读未提交','读已提交'],
    steps:[
      ['甲','将答案 A 改成 B，尚未提交'], ['乙','组卷读到未提交的 B','组卷只读到已提交的 A'],
      ['甲','撤销修改，答案仍为 A'],
    ],
    conclusions:['试卷引用了从未提交的 B。','组卷结果与最终答案一致。'],
  },
  {
    title:'不可重复读', modes:['读已提交','可重复读'],
    steps:[
      ['乙','开启组卷事务，普通查询读到 A'], ['甲','将 A 改成 B 并提交'],
      ['乙','同一事务再次查询，读到 B','同一事务再次查询，仍读到 A'],
    ],
    conclusions:['同一题目两次读取的答案不同。','两次普通查询使用同一快照。'],
  },
  {
    title:'幻读', modes:['读已提交','可重复读'],
    steps:[
      ['乙','查询已上架题目，返回 3 道'], ['甲','新增一道题并上架，提交事务'],
      ['乙','重复同一条件查询，返回 4 道','相同快照内仍返回 3 道'],
    ],
    conclusions:['同一组卷事务多读到一道试题。','当前演示使用 InnoDB 普通快照读，不包含锁定读。'],
  },
  {
    title:'乐观锁冲突', modes:['停止并提示','复核后重试'],
    steps:[
      ['甲','读取答案 A，版本 1'], ['乙','提交答案 B，版本变为 2'],
      ['甲','按版本 1 更新，受影响行数为 0'],
      ['甲','报告冲突，终止更新','复核版本 2 的内容后确认改为 C，提交版本 3'],
    ],
    conclusions:['保留版本 2，未自动覆盖。','基于新版本提交，保留明确的人工确认步骤。'],
  },
]

export function checkSample(questions, references) {
  const ids = new Set(questions.map(r => r.id))
  return [
    ['实体完整性','试题主键唯一且非空',ids.size === questions.length && !ids.has(null) && !ids.has(undefined)],
    ['参照完整性','试卷引用的题目必须存在',references.every(id => ids.has(id))],
    ['业务完整性','上架试题需要答案，状态限 0、1、2',questions.every(r =>
      [0,1,2].includes(r.status) && (r.status !== 1 || !!r.answer?.trim()))],
  ]
}

export function compareLookup(size) {
  // 模拟按题号检索，度量比较次数而非估算数据库耗时。
  const ids = Array.from({ length:size }, (_,i) => (i+1)*2)
  const target = ids.at(-1)
  let scan = 0
  for (const id of ids) {
    scan++
    if (target === id) break
  }
  let lo=0, hi=ids.length-1, binary=0
  while (lo <= hi) {
    const mid = Math.floor((lo+hi)/2)
    binary++
    if (ids[mid] === target) break
    if (ids[mid] < target) lo = mid+1
    else hi = mid-1
  }
  return { scan, binary, target }
}
