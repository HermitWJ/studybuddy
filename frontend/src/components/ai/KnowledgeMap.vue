<script setup>
import { computed, ref, watch } from 'vue'
import { Network, BookOpen, NotebookPen, Check, RotateCcw } from 'lucide-vue-next'
import Modal from '../Modal.vue'
import { useAiStore } from '@/stores/ai'
import { createKnowledgeMap } from '@/api/ai'

const props = defineProps({
  open: Boolean, resource: Object, count: Number, page: Number, saveNote: Function,
})
const emit = defineEmits(['close','locate'])
const ai = useAiStore()
const start = ref(1)
const end = ref(props.count)
const supplement = ref('')
watch(() => props.page, () => { supplement.value = ''; error.value = '' })
const editing = ref(true)
const result = ref(null)
const loading = ref(false)
const error = ref('')
const active = ref(0)
const answers = ref({})
const saved = ref({})
const saving = ref(false)
const node = computed(() => result.value?.nodes[active.value])
const groups = computed(() => {
  const map = new Map()
  result.value?.nodes.forEach((n,i) => {
    if (!map.has(n.topic)) map.set(n.topic, [])
    map.get(n.topic).push(i)
  })
  return Array.from(map)
})
const letters = 'ABCD'
const picked = computed(() => answers.value[active.value])
const score = computed(() => result.value.nodes.filter((n,i) => answers.value[i] === n.answer).length)

async function generate() {
  if (loading.value || saving.value) return
  error.value = ''
  if (!Number.isInteger(start.value) || !Number.isInteger(end.value) ||
    start.value < 1 || start.value > end.value || end.value > props.count) {
    error.value = '请填写有效的起止页码'
    return
  }
  if (!ai.ready) {
    if (ai.state === 'server_disabled') error.value = '当前环境未开启 AI 服务'
    else ai.openWizard()
    return
  }
  loading.value = true
  try {
    result.value = await createKnowledgeMap({
      resource_id: props.resource.id, start: start.value, end: end.value,
      supplement: supplement.value, page: props.page,
    })
    answers.value = {}
    saved.value = {}
    active.value = 0
    editing.value = false
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}
async function save() {
  if (saving.value) return
  saving.value = true
  const index = active.value
  const n = node.value
  try {
    const correct = n.options[letters.indexOf(n.answer)]
    const text = [n.title, n.summary, '自测：' + n.question, '答案：' + correct, n.explanation].join('\n')
    await props.saveNote(text, n.page)
    saved.value[index] = true
  } catch (e) {
    error.value = e.message
  } finally { saving.value = false }
}
</script>

<template>
  <Modal v-if="open" title="课件知识图谱" :wide="!!result && !editing" @close="emit('close')">
    <p v-if="error" role="alert" class="danger">{{ error }}</p>
    <template v-if="editing">
      <b>{{ resource.title }} · 共 {{ count }} 页</b>
      <div class="pair">
        <label>起始页<input type="number" v-model.number="start" min="1" :max="count" :disabled="loading" /></label>
        <label>结束页<input type="number" v-model.number="end" :min="start" :max="count" :disabled="loading" /></label>
      </div>
      <label>补充第 {{ page }} 页文字（选填）
        <textarea rows="3" :disabled="loading" v-model.trim="supplement" maxlength="6000"
          placeholder="扫描件没有文本层时，可粘贴当前页文字" />
      </label>
      <small>生成时会把所选课件文字与补充内容发送至已配置的 AI 模型，计一次出题调用。长课件会按页取样，可缩小范围细读。</small>
      <button class="primary" type="button" :disabled="loading || saving" @click="generate">
        <Network />{{ loading ? '正在梳理知识点与练习…' : ai.ready ? '生成图谱与练习' : '配置 AI 助手' }}
      </button>
      <button v-if="result" class="link" type="button" :disabled="loading" @click="editing=false">返回已生成图谱</button>
    </template>
    <template v-else-if="node">
      <div class="spread">
        <small>已读取 {{ result.included }} 页{{ result.truncated ? ' · 内容已取样' : '' }}
          {{ result.missing ? ' · ' + result.missing + ' 页无文字' : '' }} · 答对 {{ score }} / {{ result.nodes.length }}
        </small>
        <button type="button" class="link" @click="editing=true; error=''"><RotateCcw />重新选择范围</button>
      </div>
      <div class="map-layout">
        <div class="tree">
          <strong><Network />{{ resource.title }}</strong>
          <div class="branch" v-for="[topic,indices] in groups" :key="topic">
            <b>{{ topic }}</b>
            <button type="button" v-for="i in indices" :key="i" :aria-pressed="i===active"
              @click="active=i; error=''">
              {{ result.nodes[i].title }}<Check v-if="answers[i]===result.nodes[i].answer" />
            </button>
          </div>
        </div>
        <div class="detail stack">
          <h2>{{ node.title }}</h2>
          <p>{{ node.summary }}</p>
          <div class="spread">
            <button type="button" class="link" @click="emit('locate',node.page)"><BookOpen />回看第 {{ node.page }} 页</button>
            <button type="button" class="link" :disabled="saving || saved[active]" @click="save">
              <NotebookPen />{{ saved[active] ? '已存笔记' : '存为笔记' }}
            </button>
          </div>
          <b>随堂练习 · {{ node.question }}</b>
          <button type="button" v-for="(choice,i) in node.options" :key="i" :disabled="!!picked" class="choice"
            :class="{ correct:picked && letters[i]===node.answer, wrong:picked===letters[i] && picked!==node.answer }"
            @click="answers[active]=letters[i]">{{ letters[i] }}. {{ choice }}</button>
          <div v-if="picked" role="status">
            <b>{{ picked === node.answer ? '回答正确' : '正确答案为 ' + node.answer }}</b>
            <p>{{ node.explanation }}</p>
            <button type="button" class="link" @click="delete answers[active]">再答一次</button>
          </div>
        </div>
      </div>
      <small>AI 内容仅供参考。关闭阅读器后图谱及自测进度清空，已保存的笔记保留。</small>
    </template>
  </Modal>
</template>

<style scoped>
.map-layout { display:grid; grid-template-columns: 36% minmax(0,1fr); gap:24px; }
.tree, .detail { max-height:55vh; overflow:auto; }
.tree { padding:18px; background:var(--wash); border-radius:20px; }
.tree strong { display:flex; align-items:center; gap:8px; }
.branch { padding:14px 0 0 20px; margin-left:9px; border-left:1px solid var(--slate); }
.branch b, .branch button { position:relative; display:flex; align-items:center; }
.branch b::before, .branch button::before {
  content:''; position:absolute; left:-21px; width:20px; border-top:1px solid var(--slate);
}
.branch button, .choice {
  text-align:left; justify-content:flex-start; width:100%; padding:10px 13px;
  border-radius:12px; background:white; overflow-wrap:anywhere;
}
.branch button { margin-top:8px; }
.branch button[aria-pressed=true] { background:var(--navy); color:white; }
.detail { padding:4px 10px; gap:10px; }
.detail p { line-height:1.8; }
.choice { border:1px solid var(--line); }
.choice:disabled { color:var(--ink); }
.choice:hover:not(:disabled), .choice.correct { background:var(--wash); border-color:var(--slate); }
.choice.wrong { border-color:var(--error); }
</style>
