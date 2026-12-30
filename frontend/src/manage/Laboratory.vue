<script setup>
import { computed, ref } from 'vue'
import { FlaskConical, Play, RotateCcw, ShieldCheck, Archive, ArrowRight, Undo2 } from 'lucide-vue-next'
import { scenarios, checkSample, compareLookup } from './experiments'
import LiveLab from './LiveLab.vue'
import { labConnection } from './model'

const props = defineProps({ database: String })
const legacySQLite = ref(false)
const db = computed(() => labConnection(props.database || (legacySQLite.value ? 'sqlite' : ''), window.location))
const live = ref(true)
const measuring = computed(() => live.value && !db.value.sqlite)
const tabs = ['数据库概况','完整性检查','并发控制','索引性能','备份与恢复']
const tab = ref(2)
const index = ref(0)
const mode = ref(0)
const step = ref(0)
const scenario = computed(() => scenarios[index.value])
function select(i) { index.value=i; mode.value=0; step.value=0 }
const fault = ref(0)
const checks = computed(() => checkSample([
  {id:1,status:1,answer:'A'}, {id:fault.value===1 ? 1 : 2, status:1, answer:fault.value===3 ? '' : 'B'},
], [fault.value===2 ? 99 : 1]))
const size = ref(10000)
const lookup = computed(() => compareLookup(size.value))
const answer = ref('A')
const transaction = ref(null)
const copies = ref([])
const message = ref('示例题 Q-001 的初始答案为 A。')
function backup() {
  copies.value.unshift({id:copies.value.length+1, answer:answer.value, time:new Date().toLocaleTimeString()})
  message.value = '已保存当前答案的内存快照。'
}
function finish(commit) {
  if (commit) answer.value=transaction.value
  transaction.value=null
  message.value=commit ? '示例修改已提交。' : '已回滚，未提交的答案已丢弃。'
}
function restore(row) {
  answer.value=row.answer
  message.value='已恢复快照 ' + row.id + '，核对答案为 ' + answer.value + '。'
}
const schema = [
  ['users','用户','用户编号 → 公共内容创建人','用户名唯一',16],
  ['word_book','公共词书','词书编号 → 单词','发布状态、可见学段',6],
  ['question','公共试题','题目编号 → 试卷题目','idx_q_owner_status',6],
  ['resource','公共资料','资料编号 → 资料笔记','发布状态、可见学段',6],
  ['paper_question','试卷题目','试卷编号、题目编号','检查题目引用',3],
]
</script>

<template>
  <div class="mg-flow">
    <div class="mg-line">
      <div class="mg-switch">
        <button v-for="(t,i) in tabs" :key="t" :aria-pressed="tab===i" @click="tab=i">{{ t }}</button>
      </div>
      <div class="mg-tools">
        <span class="mg-pill solid">{{ db.label }}</span>
        <div class="mg-switch">
          <button :aria-pressed="measuring" :disabled="db.sqlite" @click="live=true">
            <FlaskConical :size="14" /> MySQL 实测
          </button>
          <button :aria-pressed="!measuring" @click="live=false">浏览器模拟</button>
        </div>
      </div>
    </div>
    <section v-if="db.sqlite" class="mg-box" role="status">
      <h2>当前只能运行浏览器模拟</h2>
      <template v-if="db.link">
        <p>要做实测，请先启动本机 MySQL 版学程，再用管理员账号登录。两个库的数据不会自动同步。</p>
        <a class="soft" :href="db.link" target="_blank" rel="noopener noreferrer">打开本机 MySQL 实验室 <ArrowRight :size="15" /></a>
      </template>
      <p v-else>要做实测，请使用连接 MySQL 的学程后端，再用管理员账号登录。</p>
    </section>
    <LiveLab v-if="measuring" :tab="tab" @sqlite="legacySQLite=true" />
    <template v-else>
    <section v-if="tab === 0" class="mg-box">
      <h2>公共题库与关联表</h2><p>以下为独立教学样例，展示逻辑关联。行数为示例值。</p>
      <table><thead><tr><th>数据表</th><th>用途</th><th>逻辑关联</th><th>索引或规则</th><th>样例行数</th></tr></thead>
        <tbody><tr v-for="r in schema" :key="r[0]"><td v-for="v in r" :key="v">{{ v }}</td></tr></tbody>
      </table>
    </section>
    <section v-else-if="tab === 1" class="mg-box">
      <div class="mg-line"><h2>完整性检查</h2><select v-model="fault" aria-label="选择数据样例">
        <option v-for="(s,i) in ['正常数据','主键重复','引用不存在的题目','已上架试题缺少答案']" :key="s" :value="i">{{ s }}</option>
      </select></div>
      <div v-for="[name,rule,ok] in checks" :key="name" class="mg-row">
        <ShieldCheck /><strong>{{ name }}</strong>{{ rule }}
        <b :class="{danger:!ok}">{{ ok?'通过':'未通过' }}</b>
      </div>
    </section>
    <section v-else-if="tab===2" class="mg-box mg-lab">
      <div class="mg-line">
        <h2>公共题库 · 事务演示</h2>
        <select v-model="mode" aria-label="对照策略" @change="step=0">
          <option v-for="(s,i) in scenario.modes" :key="s" :value="i">{{ s }}</option>
        </select>
      </div>
      <div class="mg-tools">
        <button v-for="(s,i) in scenarios" :key="s.title" :class="index===i?'primary':'soft'" @click="select(i)">
          {{ s.title }}
        </button>
      </div>
      <table class="mg-transactions"><thead><tr><th>步骤</th><th>事务甲</th><th>事务乙</th></tr></thead>
        <tbody><tr v-for="([who,a,b],i) in scenario.steps" :key="i" :class="{ current: i===step-1 }">
          <td>0{{ i+1 }}</td>
          <td v-for="actor in ['甲','乙']" :key="actor">
            {{ step>i && actor===who ? (mode && b ? b : a) : step<=i && actor===who ? '等待执行' : '—' }}
          </td>
        </tr></tbody>
      </table>
      <div class="mg-line">
        <p aria-live="polite">
          {{ step === scenario.steps.length ? scenario.conclusions[mode] : '按顺序推进两个事务，观察读取与提交的结果。' }}
        </p>
        <div class="mg-tools">
          <button class="soft" @click="step=0"><RotateCcw />重置</button>
          <button class="primary" :disabled="step===scenario.steps.length" @click="step++"><Play />下一步</button>
          <button class="mg-text" @click="step=scenario.steps.length">运行到底<ArrowRight /></button>
        </div>
      </div>
    </section>
    <section v-else-if="tab===3" class="mg-box mg-lab">
      <div class="mg-line"><h2>按题号查询 · 比较次数</h2>
        <select v-model="size" aria-label="样例规模">
          <option v-for="n in [100,1000,10000,100000]" :key="n" :value="n">{{ n.toLocaleString() }} 行</option>
        </select>
      </div>
      <p>在有序题号数组中查找末尾题号 {{ lookup.target }}。下方记录浏览器实际执行的比较次数。</p>
      <div v-for="[name,count] in [['顺序扫描',lookup.scan],['有序键二分查找',lookup.binary]]" :key="name">
        <div class="mg-line">{{ name }}<b>{{ count.toLocaleString() }} 次</b></div>
        <progress :value="count" :max="lookup.scan"></progress>
      </div>
      <p>维护有序键需要额外存储和写入成本。切换到 MySQL 实测可查看执行计划和耗时。</p>
    </section>
    <section v-else class="mg-box mg-lab">
      <div class="mg-line"><h2>题目快照与回滚</h2><button class="soft" :disabled="transaction!==null" @click="backup">
        <Archive />创建快照</button></div>
      <div class="mg-tools">
        <b>Q-001 · 已提交答案 {{ answer }}</b>
        <button v-if="transaction===null" class="primary" @click="transaction=answer">开始修改</button>
        <template v-else>
          <select v-model="transaction" aria-label="未提交答案">
            <option v-for="a in ['A','B','C','D']" :key="a">{{ a }}</option>
          </select>
          <button class="primary" @click="finish(true)">提交修改</button>
          <button class="soft" @click="finish(false)"><Undo2 />回滚</button>
        </template>
      </div>
      <p role="status">{{ message }}</p>
      <h2>快照历史</h2>
      <div v-for="r in copies" :key="r.id" class="mg-row">
        <strong>快照 {{ r.id }}</strong>{{ r.time }} · 答案 {{ r.answer }}
        <button class="mg-text" :disabled="transaction!==null" @click="restore(r)">恢复并验证</button>
      </div>
      <small v-if="!copies.length">创建快照后，可在修改答案后恢复到先前版本。</small>
    </section>
    <small>当前为浏览器示例，离开实验室即重置。完整备份与恢复只允许离线执行。</small>
    </template>
  </div>
</template>
