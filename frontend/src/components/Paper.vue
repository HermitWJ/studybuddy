<script setup>
import { computed, ref, watch, onUnmounted } from 'vue'
import { useAppStore } from '@/stores/app'
import { onBeforeRouteLeave } from 'vue-router'
import { api, confirmAction, notify } from '@/api/request'
import { types, choices } from '@/api/questions'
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
      <p v-if="details.questions.some((q) => q.qtype === 'essay')">
        简答题请对照参考答案自评，系统仅统计客观题分数。
      </p>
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
