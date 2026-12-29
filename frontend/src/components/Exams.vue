<script setup>
import { ref, watch } from 'vue'
import { Plus, Pencil, Trash2, FileCheck2, ArrowRight } from 'lucide-vue-next'
import { api, confirmAction, notify } from '@/api/request'
import { useAppStore } from '@/stores/app'
import Modal from './Modal.vue'
import Paper from './Paper.vue'
import AiQaPanel from '@/components/ai/AiQaPanel.vue'
import AiQuizModal from './AiQuizModal.vue'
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
const qa = ref()
const filters = ref({})
const collections = ref([])
const activeColl = ref('')
const collForm = ref()
const assignModal = ref()
const aiQuizOpen = ref(false)
const difficulties = { easy: '简单', medium: '中等', hard: '困难' }
const loading = ref(false)
const loadError = ref('')
const collectionsFailed = ref(false)
let version = 0
let collectionVersion = 0
async function loadCollections() {
  const id = ++collectionVersion
  try {
    const data = await api.get('/wrong-collections')
    if (id !== collectionVersion) return
    collections.value = data
    collectionsFailed.value = false
  } catch {
    if (id === collectionVersion) collectionsFailed.value = true
  }
}
async function load() {
  const paths = { 题库: '/questions', 练习卷: '/papers', 错题本: '/wrong-book' }
  const id = ++version
  const params = Object.fromEntries(
    Object.entries(filters.value).filter(([, v]) => v !== '' && v !== undefined),
  )
  let url = paths[props.tab]
  if (props.tab === '错题本' && activeColl.value) url = `/wrong-collections/${activeColl.value}/questions`
  rows.value = []
  loading.value = true
  loadError.value = ''
  try {
    const data = await api.get(url, params)
    if (id === version) rows.value = data
  } catch (error) {
    if (id === version) loadError.value = error.message || '列表加载失败'
  } finally {
    if (id === version) loading.value = false
  }
}
watch(
  () => props.tab,
  () => {
    filters.value = {}
    rows.value = []
    activeColl.value = ''
    if (props.tab === '错题本') loadCollections()
    load()
  },
  { immediate: true },
)
watch(activeColl, () => {
  if (props.tab === '错题本') load()
})
function currentColl() {
  return collections.value.find((c) => String(c.id) === String(activeColl.value)) || null
}
async function saveColl() {
  const { id, title, description } = collForm.value
  if (id) await api.patch('/wrong-collections/' + id, { title, description })
  else {
    const c = await api.post('/wrong-collections', { title, description })
    collForm.value = null
    await loadCollections()
    activeColl.value = c.id
    return
  }
  collForm.value = null
  await loadCollections()
}
async function removeCurrentColl() {
  const c = currentColl()
  if (!c) return
  if (!(await confirmAction(`删除错题本「${c.title}」？只会移除归类，不会删除题目本身。`, '删除'))) return
  await api.delete('/wrong-collections/' + c.id)
  activeColl.value = ''
  await loadCollections()
}
async function repracticeCurrent() {
  if (!app.current) {
    app.stageForm = true
    return
  }
  const ids = rows.value.map((r) => r.question_id).filter(Boolean).slice(0, 100)
  if (!ids.length) return
  const c = currentColl()
  const data = await api.post('/papers', { title: (c ? c.title : '错题') + ' · 重练', question_ids: ids })
  openPaper(data)
}
function openAssign(qids) {
  assignModal.value = { qids, selected: [] }
}
async function saveAssign() {
  const m = assignModal.value
  if (!m.selected.length) throw new Error('请至少选择一本错题本')
  for (const cid of m.selected) {
    await api.post(`/wrong-collections/${cid}/items`, { question_ids: m.qids })
  }
  notify('已加入所选错题本')
  await loadCollections()
}
async function removeFromColl(w) {
  await api.delete(`/wrong-collections/${activeColl.value}/items/${w.question_id}`)
  await Promise.all([load(), loadCollections()])
}
function onAiCreated(count) {
  notify(`已入库 ${count} 道 AI 生成题目`)
  if (props.tab === '题库') {
    filters.value.source = 'ai'
    load()
  }
}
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
          <button class="soft" @click="aiQuizOpen = true">AI 生成题库</button>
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
        <select v-model="filters.source" aria-label="题目来源方式" @change="load">
          <option :value="undefined">全部来源类型</option>
          <option value="manual">手动录入</option>
          <option value="ai">AI 生成</option>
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
      <div v-if="collectionsFailed" class="banner spread" role="alert">
        错题本目录加载失败<button type="button" class="link" @click="loadCollections">重试</button>
      </div>
      <div class="spread coll-bar">
        <div class="filters">
          <select v-model="activeColl" aria-label="错题本选择">
            <option value="">全部错题（自动池）</option>
            <option v-for="c in collections" :key="c.id" :value="c.id">{{ c.title }}（{{ c.question_count }}）</option>
          </select>
          <select v-model="filters.is_mastered" @change="load" aria-label="掌握状态">
            <option :value="undefined">全部状态</option>
            <option value="0">未掌握</option>
            <option value="1">已掌握</option>
          </select>
          <button type="button" class="soft" @click="collForm = { title: '', description: '' }">新建错题本</button>
          <template v-if="currentColl()">
            <button
              type="button"
              class="link"
              @click="collForm = { ...currentColl() }"
            >
              重命名
            </button>
            <button type="button" class="link" @click="removeCurrentColl">删除本册</button>
          </template>
        </div>
        <button v-if="activeColl" type="button" class="primary" :disabled="!rows.length" @click="repracticeCurrent">
          本册错题重练
        </button>
        <button v-else class="primary" @click="make('wrong')">错题重练</button>
      </div>
      <div class="row" v-for="w in rows" :key="w.question_id">
        <details class="item-text">
          <summary>
            {{ w.question.stem
            }}<small>{{
              activeColl ? '本册收录' : `答错 ${w.wrong_count || 1} 次` }} · {{ w.is_mastered ? '已掌握' : '未掌握'
            }}</small>
          </summary>
          <p v-for="(v, k) in choices(w.question)" :key="k">{{ k }}. {{ v }}</p>
          <p>答案 {{ w.question.answer }}　{{ w.question.analysis }}</p>
        </details>
        <button class="soft" @click="qa = { id: w.question_id, stem: w.question?.stem || '' }">问 AI</button>
        <template v-if="activeColl">
          <button type="button" class="soft" @click="removeFromColl(w)">移出本册</button>
        </template>
        <template v-else>
          <button class="soft" @click="openAssign([w.question_id])">加入错题本</button>
          <button class="soft" @click="toggle(w)">{{ w.is_mastered ? '取消掌握' : '标记掌握' }}</button>
        </template>
      </div>
    </template>
    <div v-if="loading" class="empty" role="status">正在加载{{ tab }}…</div>
    <div v-else-if="loadError" class="empty" role="alert">
      {{ loadError }}<button type="button" class="soft" @click="load">重新加载</button>
    </div>
    <div v-else-if="!rows.length" class="empty">
      {{ tab === '错题本' ? '当前范围内没有错题' : '暂无记录' }}
    </div>
  </section>
  <AiQaPanel v-if="qa" :question-id="qa.id" :stem="qa.stem" @close="qa = null" />
  <AiQuizModal v-if="aiQuizOpen" @close="aiQuizOpen = false" @created="onAiCreated" />
  <Modal v-if="collForm" :title="collForm.id ? '重命名错题本' : '新建错题本'" :save="saveColl" @close="collForm = null">
    <label>错题本名称<input v-model.trim="collForm.title" required maxlength="64" placeholder="例如：高数期末错题" /></label>
    <label>简介<textarea v-model="collForm.description" maxlength="255" /></label>
  </Modal>
  <Modal v-if="assignModal" title="加入我的错题本" submit="加入所选错题本" :save="saveAssign" @close="assignModal = null">
    <p v-if="!collections.length">还没有自建错题本，请先关闭此窗口点「新建错题本」创建一本。</p>
    <template v-else>
      <label v-for="c in collections" :key="c.id" class="inline">
        <input v-model="assignModal.selected" type="checkbox" :value="c.id" />{{ c.title }}（{{ c.question_count }} 题）
      </label>
    </template>
  </Modal>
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
