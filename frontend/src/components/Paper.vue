<script setup>
import { computed, ref, watch, onUnmounted } from 'vue'
import { useAppStore } from '@/stores/app'
import { onBeforeRouteLeave } from 'vue-router'
import { api, confirmAction, notify } from '@/api/request'
import { gradeEssay } from '@/api/ai'
import { useAiStore } from '@/stores/ai'
import { types, choices } from '@/api/questions'
import Modal from './Modal.vue'
import AiQaPanel from '@/components/ai/AiQaPanel.vue'
const props = defineProps({ paper: Object })
const emit = defineEmits(['close'])
const details = ref(props.paper)
const path = '/papers/' + props.paper.id
const index = ref(0)
const question = computed(() => details.value.questions[index.value])
const answers = ref(Object.fromEntries(props.paper.questions.map((q) => [q.id, q.user_answer || ''])))
const missing = computed(() => Object.values(answers.value).filter((v) => !v.trim()).length)
const summary = ref()
const submitted = computed(() => !!summary.value || details.value.status === 'submitted')
const busy = ref(false)
const dirty = ref(false)
const app = useAppStore()
const ai = useAiStore()
const qa = ref()
const gradeBusy = ref(false)
const gradeError = ref(null)
watch(index, () => {
  gradeError.value = null
})
async function gradeOne(q) {
  try {
    const res = await gradeEssay(props.paper.id, q.question_id || q.id)
    const target = details.value.questions.find((item) => item.id === q.id)
    if (target) Object.assign(target, { ai_score: res.ai_score, ai_feedback: res.ai_feedback })
    return { ok: true }
  } catch (e) {
    return { ok: false, message: e.message || '评阅失败', code: e.code }
  }
}
async function runGrade() {
  const q = question.value
  if (gradeBusy.value || q.qtype !== 'essay') return
  gradeBusy.value = true
  gradeError.value = null
  try {
    const r = await gradeOne(q)
    if (r.ok) ai.fetchConfig().catch(() => {})
    else gradeError.value = { message: r.message, code: r.code }
  } finally {
    gradeBusy.value = false
  }
}

const batchTip = ref('')
async function gradeAllEssays() {
  if (gradeBusy.value) return
  const essays = details.value.questions.filter((q) => q.qtype === 'essay')
  if (!essays.length) return
  gradeBusy.value = true
  batchTip.value = ''
  gradeError.value = null
  let okCount = 0
  const failures = []
  try {
    for (let i = 0; i < essays.length; i++) {
      batchTip.value = `AI 评阅进度 ${i + 1} / ${essays.length}…`
      const r = await gradeOne(essays[i])
      if (r.ok) okCount++
      else failures.push(`第 ${essays.indexOf(essays[i]) + 1} 题：${r.message}`)
    }
    ai.fetchConfig().catch(() => {})
    batchTip.value = `简答题 AI 评阅完成：成功 ${okCount} 题${failures.length ? '，失败 ' + failures.length + ' 题（可单题重试）' : ''}。`
  } finally {
    gradeBusy.value = false
  }
}

const assignModal = ref()
async function openAssign(q) {
  const list = await api.get('/wrong-collections').catch(() => [])
  if (!list.length) {
    assignModal.value = { qids: [q.question_id || q.id], options: [], selected: [], empty: true }
  } else {
    assignModal.value = { qids: [q.question_id || q.id], options: list, selected: [], empty: false }
  }
}
async function saveAssign() {
  const m = assignModal.value
  if (!m.selected.length) throw new Error('请至少选择一本错题本')
  for (const cid of m.selected) {
    await api.post('/wrong-collections/' + cid + '/items', { question_ids: m.qids })
  }
  notify('已加入所选错题本')
}
watch(
  submitted,
  (value) => {
    app.answering = !value
  },
  { immediate: true },
)
function protectDraft(event) {
  if (!dirty.value || submitted.value) return
  event.preventDefault()
  event.returnValue = true
}
window.addEventListener('beforeunload', protectDraft)
onUnmounted(() => {
  app.answering = false
  window.removeEventListener('beforeunload', protectDraft)
})
watch(
  answers,
  () => {
    dirty.value = true
  },
  { deep: true },
)
function select(key) {
  const q = question.value
  if (q.qtype !== 'multiple') {
    answers.value[q.id] = key
    return
  }
  const selected = new Set(answers.value[q.id].split(',').filter(Boolean))
  if (selected.has(key)) selected.delete(key)
  else selected.add(key)
  answers.value[q.id] = Array.from(selected).join(',')
}
async function save() {
  if (submitted.value || busy.value || !dirty.value) return
  busy.value = true
  try {
    await api.put(path + '/draft', { answers: answers.value })
    dirty.value = false
    notify('已暂存答案')
  } finally {
    busy.value = false
  }
}
async function close() {
  await save()
  emit('close')
}
onBeforeRouteLeave(async () => {
  if (busy.value) return false
  try {
    await save()
  } catch {
    return false
  }
})
async function submit() {
  if (busy.value || submitted.value) return
  const progress = missing.value ? '还有 ' + missing.value + ' 题未答' : '已完成全部题目'
  if (!(await confirmAction(progress + '，交卷后无法修改。', '交卷'))) return
  busy.value = true
  try {
    summary.value = await api.post(path + '/submit', { answers: answers.value })
    dirty.value = false
    details.value = await api.get(path)
    index.value = 0
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <section class="glass stack">
    <div class="spread">
      <h2>{{ details.title }}</h2>
      <button class="soft" :disabled="busy" @click="close">
        {{ submitted ? '返回练习卷' : '暂存并退出' }}
      </button>
    </div>
    <div v-if="submitted" class="banner">
      <b>得分 {{ summary?.score ?? details.score }} / {{ details.total_score }}</b>
      <span v-if="summary?.objective_total"
        >　客观题正确率 {{ Math.round(summary.correct_rate * 100) }}%</span
      >
      <div v-if="details.questions.some((q) => q.qtype === 'essay')" class="stack essay-tip-row">
        <p>简答题不计入上方系统客观题分数，可点「AI 评阅」获取建议分，或对照参考答案自评。</p>
        <div class="filters">
          <button type="button" class="soft" :disabled="gradeBusy" @click="gradeAllEssays">
            {{ gradeBusy ? 'AI 评阅进行中…' : '一键 AI 评阅全部简答题' }}
          </button>
          <small v-if="batchTip">{{ batchTip }}</small>
        </div>
      </div>
    </div>
    <div class="filters">
      <button
        v-for="(q, i) in details.questions"
        :key="q.id"
        :class="[
          i === index ? 'primary' : 'soft',
          { answered: answers[q.id]?.trim(), danger: q.is_correct === false },
        ]"
        @click="index = i"
      >
        {{ i + 1 }}
      </button>
    </div>
    <small>第 {{ index + 1 }} 题 · {{ types[question.qtype] }} · {{ question.score }} 分</small>
    <h2>{{ question.stem }}</h2>
    <template v-if="Object.keys(choices(question)).length">
      <button
        v-for="(v, k) in choices(question)"
        :key="k"
        class="option"
        :class="{ picked: answers[question.id].split(',').includes(k) }"
        :disabled="submitted || busy"
        @click="select(k)"
      >
        {{ k }}. {{ v }}
      </button>
    </template>
    <textarea
      v-else
      v-model="answers[question.id]"
      :readonly="submitted || busy"
      placeholder="填写答案"
      rows="4"
    />
    <div v-if="details.status === 'submitted'" class="banner">
      <strong>你的答案　{{ answers[question.id] || '未作答' }}</strong>
      <p>参考答案　{{ question.answer }}</p>
      <p>{{ question.analysis }}</p>
    </div>
    <div v-if="submitted" class="filters">
      <button type="button" class="soft" @click="qa = { id: question.question_id || question.id, stem: question.stem }">
        问 AI 这道题
      </button>
      <template v-if="question.qtype === 'essay'">
        <button type="button" class="soft" :disabled="gradeBusy" @click="runGrade">
          {{ gradeBusy ? 'AI 评阅中…' : question.ai_score != null ? '重新 AI 评阅' : 'AI 评阅' }}
        </button>
        <button type="button" class="link" :disabled="gradeBusy" @click="openAssign(question)">加入错题本</button>
      </template>
    </div>
    <div v-if="question.qtype === 'essay' && question.ai_score != null" class="banner stack ai-grade-card">
      <b>AI 建议分：{{ question.ai_score }} / {{ question.score }} 分</b>
      <p>{{ question.ai_feedback }}</p>
      <small>建议分仅供参考，不自动修改试卷得分；请结合上方参考答案自行核对确认。</small>
    </div>
    <div v-if="gradeError" class="banner err-inline">
      <b class="danger">{{ gradeError.message }}</b>
      <button
        v-if="gradeError.code === 50302"
        type="button"
        class="soft"
        @click="ai.openWizard(() => runGrade())"
      >
        去接入 AI 密钥
      </button>
      <button v-else type="button" class="link" :disabled="gradeBusy" @click="runGrade">重试</button>
    </div>
    <AiQaPanel v-if="qa" :question-id="qa.id" :stem="qa.stem" @close="qa = null" />
    <Modal
      v-if="assignModal"
      title="加入我的错题本"
      submit="加入所选错题本"
      :save="assignModal.empty ? undefined : saveAssign"
      @close="assignModal = null"
    >
      <p v-if="assignModal.empty">还没有自建错题本，请先到「错题本」页新建一本再回来归档。</p>
      <template v-else>
        <label v-for="c in assignModal.options" :key="c.id" class="inline">
          <input v-model="assignModal.selected" type="checkbox" :value="c.id" />{{ c.title }}（{{ c.question_count }} 题）
        </label>
      </template>
    </Modal>
    <div class="spread">
      <div class="inline">
        <button class="soft" :disabled="!index" @click="index--">上一题</button
        ><button class="soft" :disabled="index === details.questions.length - 1" @click="index++">
          下一题
        </button>
      </div>
      <div v-if="!submitted" class="filters">
        <small>未答 {{ missing }} 题</small
        ><button class="soft" @click="save" :disabled="busy || !dirty">暂存</button
        ><button
          class="primary"
          :disabled="busy || missing === details.questions.length"
          @click="submit"
        >
          交卷
        </button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.essay-tip-row {
  align-items: flex-start;
  gap: 6px;
}
.essay-tip-row p {
  margin: 0;
}
.ai-grade-card {
  border-color: var(--slate);
}
.ai-grade-card p {
  white-space: pre-wrap;
}
.err-inline {
  flex-direction: column;
  align-items: flex-start;
}
</style>
