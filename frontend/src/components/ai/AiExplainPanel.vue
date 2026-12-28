<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { X } from 'lucide-vue-next'
import { streamAi } from '@/api/aiStream'
import { useAiStore } from '@/stores/ai'

const props = defineProps({
  resource: { type: Object, required: true },
  pageNo: { type: Number, default: 1 },
  mode: { type: String, default: 'explain' },
  loadText: { type: Function, default: null },
  onSaveNote: { type: Function, default: null },
})
const emit = defineEmits(['close'])
const ai = useAiStore()
const dialogEl = ref()
const currentPage = ref(props.pageNo || 1)
const mode = ref(props.mode || 'explain')
const sourceText = ref('')
const answer = ref('')
const loading = ref(false)
const extracting = ref(false)
const error = ref(null)
const copied = ref(false)
const noteSaved = ref(false)
const savingNote = ref(false)
let controller = null

async function saveNote() {
  if (!props.onSaveNote || !answer.value.trim() || savingNote.value) return
  savingNote.value = true
  try {
    await props.onSaveNote(answer.value, currentPage.value)
    noteSaved.value = true
    setTimeout(() => (noteSaved.value = false), 2000)
  } catch (e) {
    error.value = { message: e.message || '保存笔记失败' }
  } finally {
    savingNote.value = false
  }
}

const modes = [
  { value: 'explain', label: '解释' },
  { value: 'knowledge', label: '知识点总结' },
  { value: 'summary', label: '总结要点' },
  { value: 'translate', label: '翻译' },
]

onMounted(() => {
  dialogEl.value?.showModal()
  extractText()
})
onUnmounted(() => {
  stop()
  if (dialogEl.value?.open) dialogEl.value.close()
})

async function extractText() {
  if (!props.loadText) return
  extracting.value = true
  try {
    sourceText.value = (await props.loadText(currentPage.value)) || ''
  } catch {
    sourceText.value = ''
  } finally {
    extracting.value = false
  }
}

async function run() {
  const text = sourceText.value.trim().slice(0, 4000)
  if (!text) {
    error.value = { message: '当前页没有提取到文字，请在下方文本框粘贴要讲解的课件内容' }
    return
  }
  if (!ai.ensureReady(() => run())) return
  controller?.abort()
  controller = new AbortController()
  loading.value = true
  answer.value = ''
  error.value = null
  copied.value = false
  await streamAi(
    'explain',
    { resource_id: props.resource.id, page_no: Number(currentPage.value) || 1, mode: mode.value, source_text: text },
    {
      signal: controller.signal,
      onDelta: (t) => {
        answer.value += t
      },
      onDone: () => {
        loading.value = false
        ai.fetchConfig().catch(() => {})
      },
      onError: (e) => {
        loading.value = false
        error.value = e
        if (e?.reason === 'KEY_INVALID') ai.fetchConfig().catch(() => {})
      },
    },
  )
  loading.value = false
}

function stop() {
  controller?.abort()
  loading.value = false
}

function close() {
  stop()
  emit('close')
}

async function copyAnswer() {
  if (!answer.value.trim()) return
  try {
    await navigator.clipboard.writeText(answer.value)
    copied.value = true
    setTimeout(() => (copied.value = false), 1800)
  } catch {
    copied.value = false
  }
}
</script>

<template>
  <dialog ref="dialogEl" class="ai-drawer" aria-label="AI 课件讲解" @cancel.prevent="close">
    <div class="stack drawer-body">
      <div class="spread">
        <div>
          <h2>AI 课件助手</h2>
          <small>{{ resource.title }} · 第 {{ currentPage }} 页</small>
        </div>
        <button type="button" class="icon" aria-label="关闭" @click="close"><X /></button>
      </div>

      <div class="tabs">
        <button
          v-for="m in modes"
          :key="m.value"
          type="button"
          :class="{ active: mode === m.value }"
          :disabled="loading"
          @click="mode = m.value"
        >
          {{ m.label }}
        </button>
      </div>

      <div class="filters page-bar">
        <label>页码 <input v-model.number="currentPage" type="number" min="1" max="9999" /></label>
        <button v-if="loadText" type="button" class="soft" :disabled="extracting || loading" @click="extractText">
          {{ extracting ? '提取中…' : '重新提取本页文字' }}
        </button>
      </div>

      <label class="stack src-label">
        <small>课件片段（最多 4000 字，可直接修改或粘贴无文本层的扫描件文字）</small>
        <textarea
          v-model="sourceText"
          rows="4"
          maxlength="4000"
          :disabled="loading"
          placeholder="本页没有可提取的文字，粘贴一段内容试试"
        />
      </label>

      <div class="filters">
        <button v-if="!loading" type="button" class="primary" :disabled="extracting" @click="run">
          {{ answer ? '重新生成' : '开始生成' }}
        </button>
        <button v-else type="button" class="soft" @click="stop">停止生成</button>
        <button
          type="button"
          class="soft"
          :disabled="!answer.trim()"
          @click="copyAnswer"
        >
          {{ copied ? '已复制' : '复制结果' }}
        </button>
        <button
          v-if="onSaveNote"
          type="button"
          class="soft"
          :disabled="!answer.trim() || savingNote"
          @click="saveNote"
        >
          {{ noteSaved ? '已存入本页笔记' : savingNote ? '保存中…' : '存为笔记' }}
        </button>
      </div>

      <div class="ai-output stack">
        <p v-if="loading && !answer" class="muted">AI 正在思考并输出…</p>
        <div class="answer-text">{{ answer }}</div>
        <div v-if="error" class="banner err-box">
          <b>{{ error.message || '生成失败，请重试' }}</b>
          <div class="filters">
            <button
              v-if="error.code === 50302"
              type="button"
              class="soft"
              @click="ai.openWizard(() => run())"
            >
              去接入 / 更新 AI 密钥
            </button>
            <button v-else type="button" class="link" :disabled="loading" @click="run">重试</button>
          </div>
        </div>
      </div>

      <small class="tip">AI 生成内容仅供参考，请以教材与老师讲解为准。</small>
    </div>
  </dialog>
</template>

<style scoped>
dialog.ai-drawer {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  margin: 0 0 0 auto;
  width: min(500px, 100vw);
  max-width: 100vw;
  height: 100dvh;
  max-height: 100dvh;
  border-radius: 22px 0 0 22px;
  background: var(--canvas);
  padding: 22px;
}
.drawer-body {
  height: 100%;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.page-bar {
  align-items: center;
}
.page-bar input {
  width: 88px;
}
.src-label {
  gap: 6px;
}
.src-label textarea {
  width: 100%;
}
.ai-output {
  flex: 1;
  overflow: auto;
  background: #fff;
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 16px;
  gap: 12px;
}
.answer-text {
  white-space: pre-wrap;
  word-break: break-word;
  line-height: 1.75;
  font-size: 14.5px;
}
.err-box {
  flex-direction: column;
  align-items: flex-start;
}
.muted {
  color: var(--muted);
}
.tip {
  color: var(--muted);
  font-size: 12px;
}
</style>
