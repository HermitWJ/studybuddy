<script setup>
import { computed, ref, watch, onMounted } from 'vue'
import { BookOpen, Plus, Pencil, Trash2, ArrowRight, Upload, Sparkles } from 'lucide-vue-next'
import { api, confirmAction, notify, uploadData } from '@/api/request'
import { useAppStore } from '@/stores/app'
import Modal from './Modal.vue'
const props = defineProps({ wrong: Boolean })
const app = useAppStore()
const books = ref([])
const scope = ref('all')
const bookId = ref('')
const wrongWords = ref([])
const draft = ref()
const genDraft = ref()
const pubDraft = ref()
const book = ref()
const words = ref([])
const input = ref('')
const queue = ref([])
const index = ref(0)
const mode = ref('card')
const answer = ref('')
const revealed = ref(false)
const busy = ref(false)
const current = computed(() => queue.value[index.value])
const choices = computed(() => {
  if (!current.value) return []
  const values = [...new Set(queue.value.map((w) => w.meaning))]
    .filter((m) => m !== current.value.meaning)
    .slice(0, 3)
  values.splice(Math.floor(Math.random() * (values.length + 1)), 0, current.value.meaning)
  return values
})
const matched = computed(() =>
  mode.value === 'spell'
    ? answer.value.trim().toLowerCase() === current.value?.spelling.toLowerCase()
    : answer.value === current.value?.meaning,
)
async function load() {
  const source = scope.value
  const rows = await api.get('/word-books', { scope: source })
  if (scope.value === source) books.value = rows
}
async function wrongList() {
  const id = bookId.value
  const rows = await api.get('/words/wrong-book', { book_id: id || undefined })
  if (id === bookId.value) wrongWords.value = rows
}
onMounted(async () => {
  await load()
  if (props.wrong) await wrongList()
})
watch(scope, load)
watch(bookId, wrongList)
async function save() {
  const { id, title, description } = draft.value
  if (id) await api.patch('/word-books/' + id, { title, description })
  else await api.post('/word-books', { title, description })
  draft.value = null
  scope.value = 'mine'
  await load()
}
async function saveFromWrong() {
  const { title, description } = genDraft.value
  const res = await api.post('/word-books', {
    title,
    description,
    from_wrong_book: true,
    source_book_id: bookId.value ? Number(bookId.value) : undefined,
  })
  genDraft.value = null
  await Promise.all([load(), wrongList(), app.refresh()])
  notify('已生成词书「' + res.title + '」，可在「词海拾贝 · 我的词书」中学习')
}
async function savePublicBook() {
  const { title, description, file } = pubDraft.value
  const res = await api.post('/word-books/import-public', uploadData(file, { title, description }))
  pubDraft.value = null
  scope.value = 'public'
  await load()
  notify('公共词书「' + res.title + '」已上架（导入 ' + res.created + ' 词），全学段用户可用')
}
async function remove(b) {
  if (!(await confirmAction('删除「' + b.title + '」及其全部单词和学习记录？'))) return
  await api.delete('/word-books/' + b.id)
  await Promise.all([load(), app.refresh()])
}
async function browse(b) {
  words.value = await api.get('/word-books/' + b.id + '/words')
  book.value = b
  input.value = ''
}
async function addWords() {
  const items = input.value
    .trim()
    .split(/\r?\n/)
    .filter((s) => s.trim())
    .map((line) => {
      const [spelling, meaning, phonetic = '', example = ''] = line.split(/[|\t]/).map((s) => s.trim())
      if (!spelling || !meaning) throw new Error('每行至少填写英文和释义，用 | 或制表符分隔')
      return { spelling, meaning, phonetic, example }
    })
  const result = await api.post('/word-books/' + book.value.id + '/words', { items })
  input.value = ''
  words.value.push(...result.words)
  book.value.word_count += result.created
  return false
}
function pickChoice(value) {
  answer.value = value
  revealed.value = true
}
function reset() {
  answer.value = ''
  revealed.value = false
}
watch(mode, reset)
async function study(b) {
  const rows = b ? await api.get('/words', { book_id: b.id, limit: 20 }) : wrongWords.value
  if (!rows.length) {
    notify('暂时没有可复习的单词')
    return
  }
  index.value = 0
  mode.value = 'card'
  reset()
  queue.value = rows
}
async function review(mastery) {
  if (busy.value) return
  busy.value = true
  try {
    await api.post('/words/' + current.value.word_id + '/review', {
      mastery,
      mode: mode.value === 'spell' ? 'spell' : 'card',
      correct: mode.value === 'card' ? mastery === 'clear' : matched.value,
    })
    index.value++
    reset()
    if (!current.value) {
      notify('本轮复习完成')
      await finish()
    }
  } finally {
    busy.value = false
  }
}
async function finish() {
  queue.value = []
  if (props.wrong) await wrongList()
  await app.refresh()
}
</script>
<template>
  <section v-if="wrong" class="glass">
    <div class="spread">
      <div class="filters">
        <select v-model="bookId" aria-label="筛选词书">
          <option value="">全部词书</option>
          <option v-for="b in books" :key="b.id" :value="b.id">{{ b.title }}</option>
        </select>
      </div>
      <div class="filters">
        <button
          class="soft"
          :disabled="!wrongWords.length"
          title="将当前生词复制生成一本新词书"
          @click="genDraft = { title: '', description: '' }"
        >
          <Sparkles />生成我的词书
        </button>
        <button class="primary" :disabled="!wrongWords.length" @click="study()">
          复习生词<ArrowRight />
        </button>
      </div>
    </div>
    <div class="row" v-for="w in wrongWords" :key="w.word_id">
      <div class="item-text">
        <strong>{{ w.spelling }}</strong
        ><small>{{ w.meaning }}</small>
      </div>
      <span class="tag">{{ w.mastery === 'fuzzy' ? '模糊' : '不认识' }}</span>
    </div>
    <div class="empty" v-if="!wrongWords.length">标记为模糊或不认识的单词会收录在这里</div>
  </section>
  <template v-else>
    <div class="spread">
      <div class="filters">
        <select v-model="scope" aria-label="词书来源">
          <option value="all">全部词书</option>
          <option value="public">公共词书</option>
          <option value="mine">我的词书</option>
        </select>
      </div>
      <div class="filters">
        <button
          v-if="app.user.role === 'admin'"
          type="button"
          class="soft"
          @click="pubDraft = { title: '', description: '', file: null }"
        >
          <Upload />上传公共词书
        </button>
        <button class="primary" @click="draft = {}"><Plus />新建词书</button>
      </div>
    </div>
    <div class="tiles">
      <section class="glass stack" v-for="b in books" :key="b.id">
        <div class="spread">
          <i><BookOpen /></i><span class="tag">{{ b.public ? '公共词书' : '我的词书' }}</span>
          <div v-if="b.can_edit" class="inline">
            <button class="icon" title="编辑词书" @click="draft = { ...b }"><Pencil /></button
            ><button class="icon" title="删除词书" @click="remove(b)"><Trash2 /></button>
          </div>
        </div>
        <h2>{{ b.title }}</h2>
        <p v-if="b.description">{{ b.description }}</p>
        <div class="spread bottom">
          <button class="link" @click="browse(b)">
            {{ b.word_count }} 词 · {{ b.can_edit ? '管理单词' : '浏览' }}
          </button>
          <button class="soft" :disabled="!b.word_count" @click="study(b)">
            开始学习<ArrowRight />
          </button>
        </div>
      </section>
    </div>
    <div v-if="!books.length" class="empty">暂无词书</div>
  </template>
  <Modal v-if="draft" :title="draft.id ? '编辑词书' : '新建词书'" :save="save" @close="draft = null">
    <label>书名<input v-model.trim="draft.title" required maxlength="100" /></label>
    <label>简介<textarea v-model="draft.description" maxlength="255" /></label>
  </Modal>
  <Modal v-if="genDraft" title="从生词本生成我的词书" submit="生成词书" :save="saveFromWrong" @close="genDraft = null">
    <p class="tip">将把当前筛选范围内「不认识 / 模糊」的前 500 个生词复制为新词书，原词书和学习记录不变。</p>
    <label>词书名称<input v-model.trim="genDraft.title" required maxlength="100" placeholder="例如：我的四级易错生词" /></label>
    <label>简介<textarea v-model="genDraft.description" maxlength="255" /></label>
  </Modal>
  <Modal v-if="pubDraft" title="上传公共词书（管理员）" submit="上传并上架" :save="savePublicBook" @close="pubDraft = null">
    <label>公共词书名<input v-model.trim="pubDraft.title" required maxlength="100" /></label>
    <label>简介<textarea v-model="pubDraft.description" maxlength="255" /></label>
    <label>词表文件（.xlsx 或 .csv，≤20MB）
      <input type="file" required accept=".xlsx,.csv" @change="pubDraft.file = $event.target.files[0]" />
    </label>
    <small>列顺序：拼写、释义、音标（选填）、例句（选填），首行表头自动跳过；上传即上架，所有学段用户均可使用。</small>
  </Modal>
  <Modal
    v-if="book"
    :title="book.title"
    :save="book.can_edit ? addWords : undefined"
    submit="添加单词"
    @close="book = null"
  >
    <div class="scroll">
      <div class="row" v-for="w in words" :key="w.id">
        <b>{{ w.spelling }}</b> {{ w.phonetic }} {{ w.meaning }}
      </div>
    </div>
    <label v-if="book.can_edit"
      >每行一个单词，可粘贴表格，最多 500 行
      <textarea
        v-model="input"
        required
        rows="4"
        placeholder="拼写 | 释义 | 音标（选填） | 例句（选填）"
      />
    </label>
  </Modal>
  <Modal v-if="current" :title="'词汇复习 · ' + (index + 1) + ' / ' + queue.length" @close="finish">
    <div class="tabs">
      <button
        type="button"
        v-for="(v, k) in { card: '翻卡', spell: '拼写', choice: '选释义' }"
        :key="k"
        :class="{ active: mode === k }"
        :disabled="revealed || (k === 'choice' && choices.length < 2)"
        @click="mode = k"
      >
        {{ v }}
      </button>
    </div>
    <div class="flash stack">
      <h1>{{ mode === 'spell' && !revealed ? current.meaning : current.spelling }}</h1>
      <span v-if="mode !== 'spell' || revealed">{{ current.phonetic }}</span>
      <template v-if="revealed">
        <strong v-if="mode !== 'card'" :class="{ danger: !matched }">{{
          matched ? '回答正确' : '再记一次'
        }}</strong>
        <b>{{ current.meaning }}</b>
        <p>{{ current.example }}</p>
      </template>
      <template v-else-if="mode === 'choice'"
        ><button
          v-for="v in choices"
          :key="v"
          class="soft"
          type="button"
          @click="pickChoice(v)"
        >
          {{ v }}
        </button></template
      >
      <input
        v-else-if="mode === 'spell'"
        placeholder="请输入英文拼写"
        v-model="answer"
        @keydown.enter.prevent="revealed = !!answer.trim()"
      />
    </div>
    <div class="spread" v-if="revealed">
      <button
        type="button"
        class="soft"
        v-for="(v, k) in { unknown: '不认识', fuzzy: '模糊', clear: '清晰' }"
        :key="k"
        :disabled="busy"
        @click="review(k)"
      >
        {{ v }}
      </button>
    </div>
    <button
      v-else-if="mode !== 'choice'"
      class="primary"
      type="button"
      :disabled="mode === 'spell' && !answer.trim()"
      @click="revealed = true"
    >
      {{ mode === 'spell' ? '检查拼写' : '翻看释义' }}
    </button>
  </Modal>
</template>
