<script setup>
import { onMounted, onUnmounted, ref, nextTick } from 'vue'
import { X, Send } from 'lucide-vue-next'
import { streamAi } from '@/api/aiStream'
import { useAiStore } from '@/stores/ai'

const props = defineProps({
  questionId: { type: Number, default: null },
  resourceId: { type: Number, default: null },
  pageNo: { type: Number, default: 1 },
  contextText: { type: String, default: '' },
  stem: { type: String, default: '' },
  initialPrompt: { type: String, default: '请讲讲这道题的思路' },
  onSaveNote: { type: Function, default: null },
})
const emit = defineEmits(['close'])
const ai = useAiStore()
const dialogEl = ref()
const history = ref([])
const draft = ref('')
const loading = ref(false)
const error = ref(null)
const savedMap = ref({})
const chatBox = ref()
let controller = null

onMounted(() => {
  dialogEl.value?.showModal()
  send(props.initialPrompt)
})

async function saveOne(m, i) {
  if (!props.onSaveNote || savedMap.value[i]) return
  try {
    await props.onSaveNote(m.content, props.pageNo)
    savedMap.value = { ...savedMap.value, [i]: true }
  } catch (e) {
    error.value = { message: e.message || '保存笔记失败' }
  }
}
onUnmounted(() => {
  stop()
  if (dialogEl.value?.open) dialogEl.value.close()
})

async function scrollBottom() {
  await nextTick()
  if (chatBox.value) chatBox.value.scrollTop = chatBox.value.scrollHeight
}

async function send(text) {
  const content = (text ?? draft.value).trim()
  if (!content || loading.value) return
  if (!ai.ensureReady(() => send(content))) return
  draft.value = ''
  error.value = null
  history.value.push({ role: 'user', content })
  const assistant = { role: 'assistant', content: '' }
  history.value.push(assistant)
  const payloadMessages = history.value
    .filter((m) => m.content.trim())
    .slice(-6)
    .map((m) => ({ role: m.role, content: m.content.slice(0, 2000) }))

  controller?.abort()
  controller = new AbortController()
  loading.value = true
  scrollBottom()
  const body = props.resourceId
    ? {
        resource_id: props.resourceId,
        page_no: props.pageNo,
        context_text: props.contextText,
        messages: payloadMessages,
      }
    : { question_id: props.questionId, messages: payloadMessages }
  await streamAi(
    'qa',
    body,
    {
      signal: controller.signal,
      onDelta: (t) => {
        assistant.content += t
        scrollBottom()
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

function retry() {
  if (loading.value) return
  if (history.value.at(-1)?.role === 'assistant' && !history.value.at(-1).content.trim()) {
    history.value.pop()
  }
  const lastUser = history.value.at(-1)
  if (lastUser?.role === 'user') {
    history.value.pop()
    send(lastUser.content)
  }
}

function clearChat() {
  if (loading.value) return
  history.value = []
  error.value = null
}

function stop() {
  controller?.abort()
  loading.value = false
}

function close() {
  stop()
  emit('close')
}
</script>

<template>
  <dialog ref="dialogEl" class="ai-drawer" aria-label="AI 题目答疑" @cancel.prevent="close">
    <div class="drawer-body stack">
      <div class="spread">
        <div>
          <h2>问 AI 这道题</h2>
          <small class="qa-stem">{{ stem }}</small>
        </div>
        <button type="button" class="icon" aria-label="关闭" @click="close"><X /></button>
      </div>

      <div ref="chatBox" class="chat-list stack">
        <div
          v-for="(m, i) in history"
          :key="i"
          class="msg-wrap"
          :class="m.role"
        >
          <div class="msg" :class="m.role">
            {{ m.content || (loading && i === history.length - 1 ? '思考中…' : '') }}
          </div>
          <button
            v-if="onSaveNote && m.role === 'assistant' && m.content.trim() && !(loading && i === history.length - 1)"
            type="button"
            class="link save-note-btn"
            :disabled="!!savedMap[i]"
            @click="saveOne(m, i)"
          >
            {{ savedMap[i] ? '已存入本页笔记' : '存为本页笔记' }}
          </button>
        </div>
        <div v-if="error" class="banner err-box">
          <b>{{ error.message || '回答失败' }}</b>
          <div class="filters">
            <button
              v-if="error.code === 50302"
              type="button"
              class="soft"
              @click="ai.openWizard(() => retry())"
            >
              去接入 / 更新 AI 密钥
            </button>
            <button v-else type="button" class="link" @click="retry">重试</button>
          </div>
        </div>
      </div>

      <div class="filters send-bar">
        <input
          v-model="draft"
          placeholder="继续追问，例如「为什么不是 B？」"
          maxlength="2000"
          :disabled="loading"
          @keydown.enter.prevent="send()"
        />
        <button v-if="!loading" type="button" class="primary" :disabled="!draft.trim()" @click="send()">
          <Send />发送
        </button>
        <button v-else type="button" class="soft" @click="stop">停止</button>
        <button type="button" class="link" :disabled="loading" @click="clearChat">清空对话</button>
      </div>
      <small class="tip">最多携带最近 6 条对话上下文；AI 生成内容仅供参考，请以教材与老师讲解为准。</small>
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
  width: min(480px, 100vw);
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
.qa-stem {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  max-width: 360px;
}
.chat-list {
  flex: 1;
  overflow: auto;
  gap: 10px;
}
.msg-wrap {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.msg-wrap.user {
  align-items: flex-end;
}
.msg-wrap.assistant {
  align-items: flex-start;
}
.msg {
  padding: 10px 14px;
  border-radius: 14px;
  white-space: pre-wrap;
  word-break: break-word;
  line-height: 1.7;
  max-width: 92%;
}
.msg.user {
  background: var(--navy);
  color: #fff;
}
.msg.assistant {
  background: #fff;
  border: 1px solid var(--line);
}
.save-note-btn {
  font-size: 12px;
  padding: 2px 6px;
  min-height: 26px;
}
.err-box {
  flex-direction: column;
  align-items: flex-start;
}
.send-bar {
  align-items: center;
  flex-wrap: nowrap;
}
.send-bar input {
  flex: 1;
  width: 100%;
  max-width: none;
}
.tip {
  color: var(--muted);
  font-size: 12px;
}
</style>
