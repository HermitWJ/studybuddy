<script setup>
import { computed, ref, watch } from 'vue'
import { Activity, Database, Play, RotateCcw } from 'lucide-vue-next'
import { api } from '@/api/request'

const props = defineProps({ tab: Number })
const emit = defineEmits(['sqlite'])
const options = [
  ['lost', '丢失修改', '两位管理员从相同的版本修改答案。比较直接写入和检查版本后写入。'],
  ['dirty', '脏读', '甲改完答案再回滚。观察乙能否读到从未提交的答案。'],
  ['repeat', '不可重复读', '乙在同一事务内两次查询，甲在两次读取之间修改答案并提交。'],
  ['phantom', '幻读', '甲新增题目并提交。乙在同一事务内两次统计符合条件的记录。'],
]
const choice = ref(0)
const mode = computed(() => ['schema', 'schema', options[choice.value][0], 'index', 'recovery'][props.tab])
const summary = computed(() => [
  '查询当前连接的表结构，查看数据库中实际生效的约束。',
  '按表查看主键、外键、唯一与检查约束。外键按约束计数，包含复合外键。',
  options[choice.value][2],
  '对同一批 4,096 条样本执行四组查询。分别禁用和指定二级索引，核对查询结果。',
  '对单行样本执行修改、回滚、提交和补偿写入。完整库恢复只能在离线隔离库操作。',
][props.tab])
const report = ref(null)
const error = ref('')
const busy = ref(false)
const step = ref(0)
const steps = computed(() => report.value?.variants?.[0].steps.length ?? 0)
const tables = computed(() => Object.entries(report.value?.tables || {}))
const columns = ['PRIMARY KEY', 'FOREIGN KEY', 'UNIQUE', 'CHECK']
let serial = 0
watch([() => props.tab, choice], () => {
  serial++
  report.value = null
  error.value = ''
  step.value = 0
})
async function execute() {
  const run = ++serial
  busy.value = true
  error.value = ''
  report.value = null
  try {
    const data = await api.post('/manage/lab', { kind: mode.value })
    if (run === serial) {
      report.value = data
      step.value = steps.value
    }
  } catch (e) {
    if (run !== serial) return
    // 兼容还没在仪表盘返回数据库类型的旧版 SQLite 预览。
    if (e.code === 50301 && e.message.includes('SQLite')) emit('sqlite')
    error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="mg-box mg-lab live">
    <div class="mg-line">
      <h2><Database :size="19" /> {{ ['当前数据库','约束清单','双会话对照','索引执行计划','回滚与补偿'][tab] }}</h2>
      <button type="button" class="primary" :disabled="busy" @click="execute">
        <Play :size="15" />{{ busy ? '运行中…' : tab < 2 ? '读取结构' : '运行实验' }}
      </button>
    </div>
    <div v-if="tab === 2" class="mg-switch">
      <button v-for="([key, label], i) in options" :key="key" :disabled="busy"
              :aria-pressed="choice === i" @click="choice = i">{{ label }}</button>
    </div>
    <p>{{ summary }}</p>
    <p v-if="error" class="danger" role="alert">{{ error }}</p>
    <div v-else-if="!report" class="rest">
      <Activity :size="28" />{{ busy ? '正在读取 MySQL 返回的数据…' : '点击右上角按钮获取本次实测结果' }}
    </div>
    <template v-if="report?.variants">
      <div class="mg-line">
        <span>回放步骤 {{ step }} / {{ steps }}</span>
        <div class="mg-tools">
          <button class="soft" @click="step=0"><RotateCcw :size="15" />重置回放</button>
          <button class="soft" :disabled="step===steps" @click="step++">下一步</button>
        </div>
      </div>
      <div class="compare">
        <article v-for="v in report.variants" :key="v.label">
          <strong>{{ v.label }}</strong>
          <small>甲 #{{ v.sessions[0] }} · 乙 #{{ v.sessions[1] }}</small>
          <ol>
            <li v-for="([actor, action], i) in v.steps" :key="i" :class="{future:i>=step}">
              <span>{{ actor }}</span>{{ i < step ? action : '待回放' }}
            </li>
          </ol>
          <b v-if="step===steps" :class="v.safe?'safe':'risk'">{{ v.safe ? '已阻止异常' : '已复现异常' }}</b>
        </article>
      </div>
      <small>每组使用两个独立连接，按固定顺序交错执行。回放只展示本次实测，重复读实验均使用普通快照读。</small>
    </template>
    <template v-if="report?.cases">
      <div class="scroll">
        <table><thead><tr><th>查询</th><th>扫描 / ms</th><th>索引 / ms</th><th>键与访问类型</th><th>估算行数</th></tr></thead>
          <tbody><tr v-for="r in report.cases" :key="r.title">
            <td>{{ r.title }}</td><td>{{ r.before.ms }}</td><td>{{ r.after.ms }}</td>
            <td>{{ r.after.key }} · {{ r.after.access }}</td><td>{{ r.before.estimate }} → {{ r.after.estimate }}</td>
          </tr></tbody>
        </table>
      </div>
      <small>每组执行 5 次取耗时中位数，包含本地连接往返。行数来自 EXPLAIN 估算，耗时受缓存和并发影响。</small>
    </template>
    <template v-if="report?.steps">
      <div class="mg-row" v-for="[action, value] in report.steps" :key="action">{{ action }}<b>{{ value }}</b></div>
      <strong :class="report.verified?'safe':'risk'">会话 #{{ report.session }} · {{ report.verified ? '样本值核对通过' : '请核对结果' }}</strong>
    </template>
    <template v-if="report?.tables">
      <strong>MySQL {{ report.version }} · {{ report.isolation }} · {{ tables.length }} 张表</strong>
      <small v-if="report.views?.length">汇总视图　{{ report.views.join(' · ') }}</small>
      <div class="scroll">
        <table><thead><tr><th>表名</th><th>主键</th><th>外键</th><th>唯一</th><th>检查</th></tr></thead>
          <tbody><tr v-for="[name, counts] in tables" :key="name">
            <td>{{ name }}</td><td v-for="col in columns" :key="col">{{ counts[col] || '—' }}</td>
          </tr></tbody>
        </table>
      </div>
    </template>
  </section>
  <small>MySQL 实测只写入专用样本表和操作日志。样本按批次隔离，执行后自动清理。</small>
</template>

<style scoped>
.live h2,.live li,.rest { display:flex; gap:10px; align-items:center }
.compare { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr)); gap:16px }
article,.rest { padding:20px; border:1px solid #dae5f0; border-radius:17px; background:#f6faff }
.rest { color:#516782; min-height:140px; justify-content:center }
article small { display:block; margin-top:6px }
ol { margin:16px 0; padding:0 }
.live li { padding:10px 0; border-top:1px solid #dfe8f1; font-size:14px }
li span { background:#e2efff; border-radius:8px; padding:4px 8px; color:#285884 }
.future { opacity:.5 }
.safe { color:#11725f }
.risk { color:#a44422 }
.scroll { overflow:auto; max-height:450px }
</style>
