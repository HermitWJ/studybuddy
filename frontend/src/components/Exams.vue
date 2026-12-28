<script setup>
import { ref, watch } from 'vue'
import { Plus, Pencil, Trash2, FileCheck2, ArrowRight } from 'lucide-vue-next'
import { api, confirmAction } from '@/api/request'
import { useAppStore } from '@/stores/app'
import Modal from './Modal.vue'
import Paper from './Paper.vue'
import { types, choices } from '@/api/questions'

const props = defineProps({ tab: String })
const emit = defineEmits(['tab', 'lock'])
const app = useAppStore()
const rows = ref([])
const selected = ref([])
const draft = ref()
const options = ref('')
const compose = ref()
const paper = ref()
const filters = ref({})
const difficulties = { easy: '简单', medium: '中等', hard: '困难' }
let version = 0
async function load() {
  const paths = { 题库: '/questions', 练习卷: '/papers', 错题本: '/wrong-book' }
  const id = ++version
  const params = Object.fromEntries(Object.entries(filters.value).filter(([, v]) => v !== ''))
  const data = await api.get(paths[props.tab], params)
  if (id === version) rows.value = data
}
watch(
  () => props.tab,
  () => {
    filters.value = {}
    rows.value = []
    load()
  },
  { immediate: true },
)
function edit(q = {}) {
  const {
    id,
    stem = '',
    qtype = 'single',
    answer = '',
    analysis = '',
    difficulty = 'medium',
    chapter = '',
    course_id = null,
  } = q
  draft.value = { id, stem, qtype, answer, analysis, difficulty, chapter, course_id }
  options.value = Object.entries(choices(q))
    .map(([key, value]) => key + '. ' + value)
    .join('\n')
}
async function saveQuestion() {
  const { id, ...q } = draft.value
  q.options = null
  if (['single', 'multiple'].includes(q.qtype)) {
    const lines = options.value
      .trim()
      .split('\n')
      .filter((s) => s.trim())
    if (lines.length < 2 || lines.length > 26) throw new Error('请填写 2 至 26 个选项')
    q.options = Object.fromEntries(
      lines.map((line, i) => {
        const labeled = line.match(/^([A-Za-z])[.、]\s*(.+)$/)
        return labeled
          ? [labeled[1].toUpperCase(), labeled[2]]
          : [String.fromCharCode(65 + i), line.trim()]
      }),
    )
    if (Object.keys(q.options).length !== lines.length) throw new Error('选项编号重复')
    q.answer = q.answer.toUpperCase().replace(/[，\s]+/g, ',')
    if (
      (q.qtype === 'single' && q.answer.length !== 1) ||
      q.answer.split(',').some((k) => !Object.hasOwn(q.options, k))
    )
      throw new Error('请检查答案和选项编号')
  }
  if (q.qtype === 'judge') q.options = { A: '正确', B: '错误' }
  if (id) await api.patch('/questions/' + id, q)
  else await api.post('/questions', q)
  draft.value = null
  await load()
}
async function remove(q) {
  if (!(await confirmAction('确定从题库移除此题？已组好的试卷会保留该题。'))) return
  await api.delete('/questions/' + q.id)
  selected.value = selected.value.filter((id) => id !== q.id)
  await load()
}
function make(mode) {
  if (!app.current) {
    app.stageForm = true
    return
  }
  compose.value = {
    mode,
    title: mode === 'wrong' ? '错题重练' : '专项练习',
    count: 10,
    qtype: '',
    chapter: '',
    course_id: null,
  }
}
function openPaper(data) {
  emit('lock', true)
  paper.value = data
}
async function create() {
  const { mode, title, count, qtype, chapter, course_id } = compose.value
  const data = { title }
  if (mode === 'manual') data.question_ids = selected.value
  else if (mode === 'wrong') Object.assign(data, { from_wrong: true, count })
  else Object.assign(data, { count, qtype: qtype || undefined, chapter, course_id })
  const result = await api.post('/papers', data)
  compose.value = null
  selected.value = []
  openPaper(result)
}
function close() {
  paper.value = null
  emit('lock', false)
  if (props.tab === '练习卷') load()
  else emit('tab', '练习卷')
}
async function toggle(w) {
  const result = await api.post('/wrong-book/' + w.question_id + '/toggle-mastered')
  w.is_mastered = result.is_mastered
  await load()
}
</script>
<template>
  <Paper v-if="paper" :paper="paper" @close="close" />
  <section v-else class="glass">
    <template v-if="tab === '题库'">
      <div class="spread">
        <h2>我的选题 · {{ selected.length }}</h2>
        <div class="filters">
          <button class="soft" @click="edit()"><Plus />录入题目</button>
          <button class="soft" @click="make('random')">随机组卷</button>
          <button class="primary" :disabled="!selected.length" @click="make('manual')">选题组卷</button>
        </div>
      </div>
      <form class="filters" @submit.prevent="load">
        <select v-model="filters.scope" aria-label="来源" @change="load">
          <option :value="undefined">全部来源</option>
          <option value="mine">自建</option>
          <option value="public">公共</option>
        </select>
        <select v-model="filters.course_id" aria-label="课程" @change="load">
          <option :value="undefined">全部课程</option>
          <option v-for="c in app.courses" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select>
        <select v-model="filters.difficulty" aria-label="难度" @change="load">
          <option :value="undefined">全部难度</option>
          <option v-for="(v, k) in difficulties" :key="k" :value="k">{{ v }}</option>
        </select>
        <select v-model="filters.qtype" aria-label="题型" @change="load">
          <option :value="undefined">全部题型</option>
          <option v-for="(v, k) in types" :key="k" :value="k">{{ v }}</option>
        </select>
        <input v-model.trim="filters.chapter" placeholder="章节" maxlength="64" />
        <input v-model.trim="filters.keyword" placeholder="搜索题干" maxlength="50" />
        <button class="soft">查询</button>
      </form>
      <div class="row" v-for="q in rows" :key="q.id">
        <input
          type="checkbox"
          :aria-label="'选择题目 ' + q.id"
          v-model="selected"
          :value="q.id"
          :disabled="selected.length >= 100 && !selected.includes(q.id)"
        />
        <details class="item-text">
          <summary>
            {{ q.stem
            }}<small
              >{{ q.public ? '公共' : '自建' }} · {{ types[q.qtype] }} · {{ difficulties[q.difficulty] }}
              {{ q.chapter }}</small
            >
          </summary>
          <p v-for="(v, k) in choices(q)" :key="k">{{ k }}. {{ v }}</p>
          <p>答案 {{ q.answer }}　{{ q.analysis }}</p>
        </details>
        <template v-if="q.can_edit"
          ><button class="icon" title="编辑题目" @click="edit(q)"><Pencil /></button
          ><button class="icon" title="删除题目" @click="remove(q)"><Trash2 /></button
        ></template>
      </div>
    </template>
    <template v-else-if="tab === '练习卷'">
      <div class="spread">
        <h2><FileCheck2 />练习记录</h2>
        <button class="primary" @click="make('random')"><Plus />随机组卷</button>
      </div>
      <div v-for="p in rows" :key="p.id" class="row">
        <div class="item-text">
          <strong>{{ p.title }}</strong
          ><small
            >{{ p.created_at.slice(0, 10) }} · {{ p.question_count }} 题 ·
            {{ p.status === 'draft' ? '草稿' : p.score + ' 分' }}</small
          >
        </div>
        <button class="soft" @click="api.get('/papers/' + p.id).then(openPaper)">
          {{ p.status === 'draft' ? '继续作答' : '查看解析' }}<ArrowRight />
        </button>
      </div>
    </template>
    <template v-else>
      <div class="spread">
        <div class="filters">
          <select v-model="filters.is_mastered" @change="load" aria-label="掌握状态">
            <option :value="undefined">全部错题</option>
            <option value="0">未掌握</option>
            <option value="1">已掌握</option>
          </select>
        </div>
        <button class="primary" @click="make('wrong')">错题重练</button>
      </div>
      <div class="row" v-for="w in rows" :key="w.id">
        <details class="item-text">
          <summary>
            {{ w.question.stem
            }}<small>答错 {{ w.wrong_count }} 次 · {{ w.is_mastered ? '已掌握' : '未掌握' }}</small>
          </summary>
          <p v-for="(v, k) in choices(w.question)" :key="k">{{ k }}. {{ v }}</p>
          <p>答案 {{ w.question.answer }}　{{ w.question.analysis }}</p>
        </details>
        <button class="soft" @click="toggle(w)">{{ w.is_mastered ? '取消掌握' : '标记掌握' }}</button>
      </div>
    </template>
    <div v-if="!rows.length" class="empty">暂无记录</div>
  </section>
  <Modal
    v-if="draft"
    :title="draft.id ? '编辑题目' : '录入题目'"
    :save="saveQuestion"
    @close="draft = null"
  >
    <div class="pair">
      <label
        >课程<select v-model="draft.course_id">
          <option :value="null">不关联</option>
          <option v-for="c in app.courses" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select></label
      >
      <label>章节<input v-model.trim="draft.chapter" maxlength="64" /></label>
      <label
        >题型<select v-model="draft.qtype" @change="draft.answer = ''">
          <option v-for="(v, k) in types" :key="k" :value="k">{{ v }}</option>
        </select></label
      >
      <label
        >难度<select v-model="draft.difficulty">
          <option v-for="(v, k) in difficulties" :key="k" :value="k">{{ v }}</option>
        </select></label
      >
    </div>
    <label>题干<textarea v-model.trim="draft.stem" required /></label>
    <label v-if="['single', 'multiple'].includes(draft.qtype)"
      >选项（每行一项，按 A、B、C 排序）<textarea v-model="options" required rows="4" />
    </label>
    <label
      >参考答案
      <select v-if="draft.qtype === 'judge'" v-model="draft.answer" required>
        <option value="A">正确</option>
        <option value="B">错误</option>
      </select>
      <input
        v-else
        v-model.trim="draft.answer"
        required
        :placeholder="draft.qtype === 'multiple' ? '例如 A,B' : draft.qtype === 'single' ? '例如 A' : ''"
      />
    </label>
    <label>解析<textarea v-model.trim="draft.analysis" /></label>
  </Modal>
  <Modal
    v-if="compose"
    :title="{ manual: '选题组卷', random: '随机组卷', wrong: '错题重练' }[compose.mode]"
    :save="create"
    submit="生成试卷"
    @close="compose = null"
  >
    <label>试卷名称<input v-model.trim="compose.title" required maxlength="150" /></label>
    <template v-if="compose.mode === 'random'">
      <label
        >课程<select v-model="compose.course_id">
          <option :value="null">全部课程</option>
          <option v-for="c in app.courses" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select></label
      >
      <label
        >题型<select v-model="compose.qtype">
          <option value="">全部题型</option>
          <option v-for="(v, k) in types" :key="k" :value="k">{{ v }}</option>
        </select></label
      >
      <label>章节<input v-model.trim="compose.chapter" placeholder="全部章节" /></label>
    </template>
    <label v-if="compose.mode !== 'manual'"
      >最多抽取题数<input type="number" min="1" max="100" required v-model.number="compose.count"
    /></label>
    <p v-else>已选 {{ selected.length }} 题</p>
  </Modal>
</template>
