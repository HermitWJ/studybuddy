<script setup>
import { computed, inject, ref } from 'vue'
import { Download } from 'lucide-vue-next'
import Modal from '@/components/Modal.vue'
import { api, uploadData } from '@/api/request'
import { statuses } from './model'

const props = defineProps({ initial: Object })
const emit = defineEmits(['close', 'imported'])
const { data, reload } = inject('management')
const type = ref(props.initial.type)
const book = ref(props.initial.id || '')
const title = ref(props.initial.title || '')
const file = ref(null)
const status = ref(0)
const preview = ref(null)
const result = ref(null)
const saving = ref(false)
const books = computed(() => data.resources.filter(r => r.kind === 'book'))
const words = computed(() => type.value === 'book')
const url = computed(() => '/manage/import/' + type.value)

function reset() {
  book.value = ''
  title.value = ''
  file.value = null
  status.value = 0
  preview.value = null
}
function selectFile(event) {
  preview.value = null
  file.value = event.target.files[0]
  if (file.value && !title.value) title.value = file.value.name.replace(/\.[^.]+$/, '').slice(0,100)
}
async function template() {
  const name = words.value ? '词书导入模板.xlsx' : '题库导入模板.xlsx'
  const blob = await api.download(url.value)
  const el = document.createElement('a')
  el.href = URL.createObjectURL(blob)
  el.download = name
  el.click()
  setTimeout(() => URL.revokeObjectURL(el.href), 2000)
}
async function submit() {
  if (result.value) return
  saving.value = true
  try {
    const target = books.value.find(r => r.id === book.value)
    const body = uploadData(file.value, {
      confirm: !!preview.value, title: title.value, status: status.value,
      book_id: target?.id.split(':')[1], version: target?.version,
    })
    const response = await api.post(url.value, body, { timeout: 90000 })
    if (!preview.value) preview.value = response
    else {
      result.value = response
      emit('imported')
      await reload()
    }
    return false
  } finally { saving.value = false }
}
</script>

<template>
  <Modal title="批量导入公共资源" :save="submit" :submit="result ? '完成' : preview ? '确认导入' : '校验并预览'"
    @close="emit('close')">
    <div v-if="result" class="stack" role="status">
      <h2>新增 {{ result.created }} 条，跳过重复 {{ result.skipped }} 条</h2>
      <p>{{ book ? '已追加到原词书，发布状态不变。' : '新增内容状态：' + statuses[status] }}</p>
    </div>
    <fieldset v-else class="stack" :disabled="saving">
      <div class="spread">
        <select aria-label="导入类型" v-model="type" @change="reset">
          <option value="book">公共词书</option><option value="question">公共题库</option>
        </select>
        <button class="link" type="button" @click="template"><Download />下载 Excel 模板</button>
      </div>
      <small v-if="words">按单词、释义、音标、例句排列，后两项可选。最多 2000 行，已有单词自动跳过。</small>
      <small v-else>支持单选、多选、判断、填空和简答。多选答案用逗号分隔，最多 500 行，同题型同题干自动跳过。</small>
      <label>选择 CSV 或 Excel 文件（.xlsx，最多 20 MB）
        <input :key="type" type="file" required accept=".csv,.xlsx" @change="selectFile" />
      </label>
      <label v-if="words">导入到
        <select v-model="book"><option value="">新建词书</option>
          <option v-for="r in books" :key="r.id" :value="r.id">{{ r.title }} · {{ statuses[r.status] }}</option>
        </select>
      </label>
      <label v-if="words && !book">词书名称<input required v-model.trim="title" maxlength="100" /></label>
      <label v-if="!book">发布状态
        <select v-model="status"><option v-for="(s,i) in statuses" :key="s" :value="i">{{ s }}</option></select>
      </label>
      <small v-else>追加到已上架词书后，新增词条立即可见。</small>
      <small>模板含示例，请先替换示例行。只读取第一张工作表。</small>
      <div v-if="preview" class="sample">
        <b>已校验 {{ preview.total }} 行 · 预览前 {{ preview.sample.length }} 行</b>
        <small v-for="(r,i) in preview.sample" :key="i">{{ r.spelling || r.stem }} · {{ r.meaning || r.answer }}</small>
      </div>
    </fieldset>
  </Modal>
</template>
<style scoped>
fieldset { border:0; padding:0; margin:0; }
.spread select { width:auto; }
.sample { border-radius:14px; background:var(--wash); padding:14px; max-height:165px; overflow:auto; }
.sample small { margin-top:6px; }
</style>
