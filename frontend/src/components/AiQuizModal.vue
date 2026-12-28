<script setup>
import { computed, onMounted, ref } from 'vue'
import { api } from '@/api/request'
import { useAppStore } from '@/stores/app'
import Modal from './Modal.vue'
import { types } from '@/api/questions'

const emit = defineEmits(['close', 'created'])
const app = useAppStore()

const form = ref({
  courseIds: [],
  resourceIds: [],
  prompt: '',
  qtypes: ['single', 'multiple', 'judge'],
  count: 5,
  difficulty: 'medium',
})
const resources = ref([])
const phase = ref('form')
const drafts = ref([])
const droppedCount = ref(0)
const saving = ref(false)

onMounted(async () => {
  resources.value = await api.get('/resources', { scope: 'all' }).catch(() => [])
})

const submitText = computed(() => (phase.value === 'preview' ? '确认入库所选题目' : 'AI 生成题目草稿'))
const checkedCount = computed(() => drafts.value.filter((d) => d._checked).length)

async function onPrimary() {
  if (phase.value === 'form') {
    const payload = {
      count: form.value.count,
      difficulty: form.value.difficulty,
      qtypes: form.value.qtypes,
    }
    if (form.value.courseIds.length) payload.course_ids = form.value.courseIds
    if (form.value.resourceIds.length) payload.resource_ids = form.value.resourceIds
    if (form.value.prompt) payload.prompt = form.value.prompt
    const res = await api.post('/ai/generate-questions', payload, {
      timeout: 90000,
      silentCodes: [40001, 50302, 50201, 42902, 50401],
    })
    drafts.value = res.drafts.map((d) => ({ ...d, _checked: true }))
    droppedCount.value = res.dropped_count
    if (!drafts.value.length) throw new Error('本次未生成可用草稿，请调整提示词重试')
    phase.value = 'preview'
    return false
  }
  const selected = drafts.value.filter((d) => d._checked).map(({ _checked, ...rest }) => rest)
  if (!selected.length) throw new Error('请至少勾选一道要入库的题目')
  saving.value = true
  try {
    const res = await api.post('/questions/batch-create', { items: selected })
    emit('created', res.created)
    return true
  } catch (e) {
    throw new Error(e.message || '入库失败，请检查勾选题目的选项与答案')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Modal :title="phase === 'form' ? 'AI 生成自测题库' : '预览并勾选入库'" :save="onPrimary" :submit="submitText" wide @close="emit('close')">
    <template v-if="phase === 'form'">
      <p class="tip">根据课程课表、所选课件正文和你的提示词生成自测题；生成后先预览确认，不会直接写入题库。</p>
      <label>
        关联课程（可多选，Ctrl/Shift 多选；最多 10 门）
        <select v-model="form.courseIds" multiple size="4" class="multi-select">
          <option v-for="c in app.courses" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select>
      </label>
      <label>
        参考课件（可多选；最多 20 份，后端自动提取 PDF/PPT 正文）
        <select v-model="form.resourceIds" multiple size="5" class="multi-select">
          <option v-for="r in resources" :key="r.id" :value="r.id">
            {{ r.course_name ? '[' + r.course_name + '] ' : '' }}{{ r.title }}（{{ r.file_type }}）
          </option>
        </select>
      </label>
      <label>
        提示词（如「重点考第三章关系代数与 SQL 查询」）
        <textarea v-model.trim="form.prompt" rows="3" maxlength="1000" placeholder="可只填提示词，也可以配合上方课程/课件一起使用" />
      </label>
      <div class="pair">
        <label>
          题型（可多选）
          <select v-model="form.qtypes" multiple size="5" class="multi-select">
            <option v-for="(label, key) in types" :key="key" :value="key">{{ label }}</option>
          </select>
        </label>
        <div class="stack">
          <label>题量（1~15 道）<input v-model.number="form.count" type="number" min="1" max="15" required /></label>
          <label>
            难度
            <select v-model="form.difficulty">
              <option value="easy">简单</option>
              <option value="medium">中等</option>
              <option value="hard">困难</option>
            </select>
          </label>
        </div>
      </div>
    </template>

    <template v-else>
      <div class="spread">
        <p>本次有效草稿 {{ drafts.length }} 道（已自动剔除 {{ droppedCount }} 条不合格草稿），已勾选 {{ checkedCount }} 道。可直接修改题干和答案后入库。</p>
        <button type="button" class="link" @click="phase = 'form'">← 返回重新生成</button>
      </div>
      <div class="draft-list stack">
        <div v-for="(d, i) in drafts" :key="i" class="draft-card stack">
          <label class="inline">
            <input v-model="d._checked" type="checkbox" />第 {{ i + 1 }} 题 · {{ types[d.qtype] || d.qtype }}
          </label>
          <label>题干<textarea v-model="d.stem" rows="2" /></label>
          <div class="pair">
            <label>答案<input v-model="d.answer" /></label>
            <label>解析<textarea v-model="d.analysis" rows="1" /></label>
          </div>
        </div>
      </div>
    </template>
  </Modal>
</template>

<style scoped>
.tip {
  color: var(--muted);
  font-size: 13px;
}
.multi-select {
  width: 100%;
  max-width: none;
}
.draft-list {
  max-height: 48dvh;
  overflow: auto;
}
.draft-card {
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 10px;
  background: var(--wash);
  gap: 6px;
}
.draft-card textarea {
  width: 100%;
}
</style>
