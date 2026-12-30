<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { X, ChevronLeft, ChevronRight, Download } from 'lucide-vue-next'
import { api, mediaUrl } from '@/api/request'
import KnowledgeMap from './ai/KnowledgeMap.vue'
import AiExplainPanel from '@/components/ai/AiExplainPanel.vue'
import AiQaPanel from '@/components/ai/AiQaPanel.vue'

const props = defineProps({ resource: { type: Object, required: true } })
const emit = defineEmits(['close'])

const dialogEl = ref()
const stageEl = ref()
const pageInputRef = ref()
const pagesData = ref(null)
const loadError = ref('')
const pageNo = ref(1)
const mode = ref('browse')
const hlColor = ref('#6998c3')
const notes = ref([])
const noteError = ref('')
const dragStart = ref(null)
const dragNow = ref(null)
const pendingPos = ref(null)
const newNoteText = ref('')
const editId = ref(null)
const editText = ref('')
const graphOpen = ref(false)
const aiPanel = ref() // { kind: 'explain'|'knowledge' }
const qaPanel = ref() // { contextText }
const pdfBlobUrl = ref('')
const pdfBusy = ref(false)
const pageBusy = ref(false)

const pageList = computed(() => pagesData.value?.pages || [])
const pageCount = computed(() => pagesData.value?.page_count || 0)
const currentPageObj = computed(() => pageList.value.find((p) => p.page_no === pageNo.value) || pageList.value[0])
const currentSrc = computed(() => (currentPageObj.value ? mediaUrl(currentPageObj.value.url) : ''))
const pageNotes = computed(() => notes.value.filter((n) => n.page_no === pageNo.value))
const modeTip = computed(() =>
  mode.value === 'highlight'
    ? '按住鼠标在页面上拖拽框选区域，松开即保存荧光标注'
    : mode.value === 'note'
      ? '点击页面上任意位置放置打字笔记'
      : '当前为浏览模式（不会误触批注）',
)

onMounted(() => {
  dialogEl.value?.showModal()
  window.addEventListener('mousemove', onMove)
  window.addEventListener('mouseup', onUp)
  loadAll()
})
onUnmounted(() => {
  window.removeEventListener('mousemove', onMove)
  window.removeEventListener('mouseup', onUp)
  revokePdfUrl()
  if (dialogEl.value?.open) dialogEl.value.close()
})

async function loadAll() {
  loadError.value = ''
  try {
    const [pdata, notesRows] = await Promise.all([
      api.get(`/resources/${props.resource.id}/pages`),
      api.get(`/resources/${props.resource.id}/notes`),
    ])
    pagesData.value = pdata
    notes.value = notesRows
  } catch (e) {
    loadError.value = e.message || '课件加载失败'
  }
}

async function fetchPageText(page = pageNo.value) {
  const d = await api.get(`/resources/${props.resource.id}/text`, { page_no: page })
  return d.text || ''
}

function revokePdfUrl() {
  if (pdfBlobUrl.value) {
    URL.revokeObjectURL(pdfBlobUrl.value)
    pdfBlobUrl.value = null
  }
}
function closePdfOverlay() {
  revokePdfUrl()
}

function goPage(delta) {
  const next = pageNo.value + delta
  if (next < 1 || next > pageCount.value) return
  pageNo.value = next
  dialogEl.value?.querySelector('.viewer-scroll')?.scrollTo(0, 0)
  pendingPos.value = null
}

function pointRatio(event) {
  const el = stageEl.value
  if (!el) return { x: 0, y: 0 }
  const r = el.getBoundingClientRect()
  const x = Math.min(1, Math.max(0, (event.clientX - r.left) / r.width))
  const y = Math.min(1, Math.max(0, (event.clientY - r.top) / r.height))
  return { x, y }
}

function onDown(event) {
  if (mode.value !== 'highlight' || event.button !== 0 || pageBusy.value) return
  const p = pointRatio(event)
  dragStart.value = p
  dragNow.value = p
  event.preventDefault()
}
function onMove(event) {
  if (!dragStart.value) return
  dragNow.value = pointRatio(event)
}
async function onUp() {
  if (!dragStart.value) return
  const r = previewRect.value
  dragStart.value = null
  dragNow.value = null
  if (!r || r[2] < 0.01 || r[3] < 0.006) return
  await saveHighlight(r)
}

const previewRect = computed(() => {
  if (!dragStart.value || !dragNow.value) return null
  const x = Math.min(dragStart.value.x, dragNow.value.x)
  const y = Math.min(dragStart.value.y, dragNow.value.y)
  const w = Math.abs(dragNow.value.x - dragStart.value.x)
  const h = Math.abs(dragNow.value.y - dragStart.value.y)
  return [x, y, w, h]
})

async function saveHighlight(rect) {
  pageBusy.value = true
  noteError.value = ''
  try {
    const n = await api.post(`/resources/${props.resource.id}/notes`, {
      page_no: pageNo.value,
      note_type: 'highlight',
      content: '',
      color: hlColor.value,
      rects: [rect],
    })
    notes.value.push(n)
  } catch (e) {
    noteError.value = e.message || '保存荧光标注失败'
  } finally {
    pageBusy.value = false
  }
}

async function onStageClick(event) {
  if (mode.value !== 'note') return
  const p = pointRatio(event)
  pendingPos.value = p
  newNoteText.value = ''
  await nextTick()
  pageInputRef.value?.focus()
}

async function saveTypedNote() {
  if (!newNoteText.value.trim() || !pendingPos.value) return
  noteError.value = ''
  try {
    const n = await api.post(`/resources/${props.resource.id}/notes`, {
      page_no: pageNo.value,
      note_type: 'text',
      content: newNoteText.value.trim(),
      rects: [[pendingPos.value.x, pendingPos.value.y, 0.42, 0.06]],
    })
    notes.value.push(n)
    pendingPos.value = null
    newNoteText.value = ''
  } catch (e) {
    noteError.value = e.message || '保存笔记失败'
  }
}

function startEdit(n) {
  editId.value = n.id
  editText.value = n.content || ''
}
async function saveEdit(n) {
  if (n.note_type === 'text' && !editText.value.trim()) {
    noteError.value = '笔记内容不能为空'
    return
  }
  try {
    const updated = await api.patch(`/resource-notes/${n.id}`, { content: editText.value })
    const idx = notes.value.findIndex((x) => x.id === n.id)
    if (idx >= 0) notes.value[idx] = updated
    editId.value = null
  } catch (e) {
    noteError.value = e.message || '更新笔记失败'
  }
}
async function removeNote(n) {
  try {
    await api.delete(`/resource-notes/${n.id}`)
    notes.value = notes.value.filter((x) => x.id !== n.id)
  } catch (e) {
    noteError.value = e.message || '删除批注失败'
  }
}

async function saveExplainNote(text, page) {
  const n = await api.post(`/resources/${props.resource.id}/notes`, {
    page_no: page || pageNo.value,
    note_type: 'text',
    content: text.slice(0, 2000),
    from_ai: true,
    rects: [[0.05, 0.06, 0.42, 0.08]],
  })
  notes.value.push(n)
}

async function openQa() {
  const text = await fetchPageText(pageNo.value).catch(() => '')
  qaPanel.value = { contextText: text, pageNo: pageNo.value }
}

async function fetchAnnotatedPdfBlob() {
  return api.download(`/resources/${props.resource.id}/annotated-pdf`)
}

async function previewAnnotatedPdf() {
  if (pdfBusy.value) return
  pdfBusy.value = true
  noteError.value = ''
  try {
    const blob = await fetchAnnotatedPdfBlob()
    revokePdfUrl()
    pdfBlobUrl.value = URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }))
  } catch (e) {
    noteError.value = e.message || '生成批注 PDF 失败'
  } finally {
    pdfBusy.value = false
  }
}

async function downloadAnnotatedPdf() {
  if (pdfBusy.value) return
  pdfBusy.value = true
  noteError.value = ''
  try {
    const blob = await fetchAnnotatedPdfBlob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${props.resource.title || '课件'}_我的批注.pdf`
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 3000)
  } catch (e) {
    noteError.value = e.message || '下载批注 PDF 失败'
  } finally {
    pdfBusy.value = false
  }
}

function rectStyle(r) {
  const x = Math.min(1, Math.max(0, Number(r[0])))
  const y = Math.min(1, Math.max(0, Number(r[1])))
  return { left: `${x * 100}%`, top: `${y * 100}%`, width: `${Number(r[2]) * 100}%`, height: `${Number(r[3]) * 100}%` }
}

function noteMarkerStyle(n) {
  const r = Array.isArray(n.rects) && n.rects[0] ? n.rects[0] : [0.05, 0.1]
  return { left: `${Number(r[0]) * 100}%`, top: `${Number(r[1]) * 100}%` }
}

function closeReader() {
  revokePdfUrl()
  emit('close')
}
</script>

<template>
  <dialog ref="dialogEl" class="reader-dialog" :aria-label="'阅读批注：' + resource.title" @cancel.prevent="closeReader">
    <div class="reader-shell stack">
      <div class="spread">
        <div>
          <h2>{{ resource.title }}</h2>
          <small>
            {{ resource.course_name ? '关联课程：' + resource.course_name + ' · ' : '' }}
            {{ resource.file_type.toUpperCase() }} 课件阅读与批注
          </small>
        </div>
        <button type="button" class="icon" aria-label="关闭阅读器" @click="closeReader"><X /></button>
      </div>

      <div class="reader-toolbar filters">
        <button class="icon" title="上一页" :disabled="pageNo <= 1 || !pagesData" @click="goPage(-1)">
          <ChevronLeft />
        </button>
        <span class="page-info">第 {{ pageNo }} / {{ pageCount || '-' }} 页</span>
        <button class="icon" title="下一页" :disabled="!pagesData || pageNo >= pageCount" @click="goPage(1)">
          <ChevronRight />
        </button>

        <div class="tabs">
          <button type="button" :class="{ active: mode === 'browse' }" @click="mode = 'browse'">浏览</button>
          <button type="button" :class="{ active: mode === 'highlight' }" @click="mode = 'highlight'">荧光笔</button>
          <button type="button" :class="{ active: mode === 'note' }" @click="mode = 'note'">打字笔记</button>
        </div>
        <div v-if="mode === 'highlight'" class="colors">
          <button
            v-for="c in ['#6998c3', '#a9c9e6', '#456d90', '#d89a96']"
            :key="c"
            type="button"
            class="swatch"
            :class="{ picked: hlColor === c }"
            :style="{ background: c }"
            :aria-label="'选择颜色 ' + c"
            @click="hlColor = c"
          />
        </div>

        <div class="filters ai-tools">
          <button type="button" class="soft" :disabled="!pagesData" @click="aiPanel = { kind: 'explain' }">
            AI 讲解
          </button>
          <button type="button" class="soft" :disabled="!pagesData" @click="aiPanel = { kind: 'knowledge' }">
            单页总结
          </button>
          <button type="button" class="primary" :disabled="!pagesData" @click="graphOpen = true">
            知识图谱
          </button>
          <button type="button" class="soft" :disabled="!pagesData" @click="openQa">AI 答疑</button>
        </div>
        <div class="filters pdf-tools">
          <button type="button" class="soft" :disabled="pdfBusy" @click="previewAnnotatedPdf">
            {{ pdfBusy ? '处理中…' : '预览批注 PDF' }}
          </button>
          <button type="button" class="soft" :disabled="pdfBusy" @click="downloadAnnotatedPdf">下载批注 PDF</button>
          <a class="link" :href="mediaUrl(resource.url)" download title="下载原文件"><Download /></a>
        </div>
      </div>
      <small class="mode-tip">{{ modeTip }}</small>

      <div v-if="loadError" class="banner error-banner">
        <b>{{ loadError }}</b>
        <a class="soft" :href="mediaUrl(resource.url)" download>下载原文件</a>
      </div>

      <div v-else class="reader-body">
        <div class="viewer-scroll">
          <div v-if="!pagesData" class="empty">正在生成课件页图…</div>
          <div
            v-else
            ref="stageEl"
            class="page-stage"
            :class="{ drag: mode !== 'browse' }"
            @mousedown="onDown"
            @click="onStageClick"
          >
            <img v-if="currentSrc" :src="currentSrc" :alt="'第 ' + pageNo + ' 页'" draggable="false" />
            <div
              v-for="n in pageNotes"
              :key="'n' + n.id"
            >
              <template v-if="n.note_type === 'highlight'">
                <div
                  v-for="(r, ri) in n.rects || []"
                  :key="n.id + '-' + ri"
                  class="hl-box"
                  :style="{ ...rectStyle(r), backgroundColor: n.color }"
                />
              </template>
              <button
                v-else
                type="button"
                class="note-pin"
                :style="noteMarkerStyle(n)"
                title="点击在右侧查看/编辑这条笔记"
                @click.stop="startEdit(n)"
              >
                记
              </button>
            </div>
            <div v-if="previewRect" class="hl-preview" :style="rectStyle(previewRect)" />
          </div>
        </div>

        <aside class="notes-side stack">
          <div class="spread">
            <b>本页批注（{{ pageNotes.length }}）</b>
          </div>
          <div v-if="noteError" class="danger">{{ noteError }}</div>
          <div v-if="pendingPos" class="note-editor stack">
            <small>在第 {{ pageNo }} 页插入打字笔记</small>
            <textarea
              ref="pageInputRef"
              v-model="newNoteText"
              rows="3"
              maxlength="2000"
              placeholder="输入笔记内容…"
              @keydown.ctrl.enter.prevent="saveTypedNote"
            />
            <div class="filters">
              <button type="button" class="primary" :disabled="!newNoteText.trim()" @click="saveTypedNote">保存</button>
              <button type="button" class="link" @click="pendingPos = null">取消</button>
            </div>
          </div>
          <div class="notes-list stack">
            <div v-for="n in pageNotes" :key="n.id" class="note-card stack">
              <div class="spread">
                <span class="tag" :style="{ borderColor: n.color }">
                  {{ n.note_type === 'highlight' ? '荧光标注' : n.from_ai ? 'AI 笔记' : '打字笔记' }}
                </span>
                <div class="filters">
                  <button v-if="editId !== n.id" type="button" class="link" @click="startEdit(n)">编辑</button>
                  <button type="button" class="link danger" @click="removeNote(n)">删除</button>
                </div>
              </div>
              <template v-if="editId === n.id">
                <textarea v-model="editText" rows="3" maxlength="2000" />
                <div class="filters">
                  <button type="button" class="soft" @click="saveEdit(n)">保存修改</button>
                  <button type="button" class="link" @click="editId = null">取消</button>
                </div>
              </template>
              <small v-else-if="n.content">{{ n.content }}</small>
              <div v-if="n.note_type === 'highlight'" class="swatch inline-swatch" :style="{ background: n.color }" />
            </div>
            <div v-if="!pageNotes.length" class="empty small-empty">本页还没有批注</div>
          </div>
        </aside>

        <div v-if="pdfBlobUrl" class="pdf-overlay stack">
          <div class="spread">
            <b>带批注 PDF 预览（批注已写入 PDF）</b>
            <button type="button" class="soft" @click="closePdfOverlay">返回批注编辑</button>
          </div>
          <iframe :src="pdfBlobUrl" title="批注 PDF 预览" />
        </div>
      </div>

      <KnowledgeMap v-if="pagesData" :open="graphOpen" :resource="resource" :page="pageNo"
        :count="pageCount" :save-note="saveExplainNote" @close="graphOpen = false"
        @locate="n => { graphOpen = false; goPage(n - pageNo) }" />
      <AiExplainPanel
        v-if="aiPanel"
        :resource="resource"
        :mode="aiPanel.kind"
        :page-no="pageNo"
        :load-text="fetchPageText"
        :on-save-note="saveExplainNote"
        @close="aiPanel = null"
      />
      <AiQaPanel
        v-if="qaPanel"
        :resource-id="resource.id"
        :page-no="qaPanel.pageNo"
        :context-text="qaPanel.contextText"
        :stem="resource.title"
        initial-prompt="请结合这一页课件内容帮我梳理重点并答疑"
        :on-save-note="saveExplainNote"
        @close="qaPanel = null"
      />
    </div>
  </dialog>
</template>

<style scoped>
dialog.reader-dialog {
  width: min(1220px, 97vw);
  max-width: 97vw;
  height: 94dvh;
  max-height: 94dvh;
  background: var(--frost);
  border-radius: 22px;
  padding: 20px;
}
.reader-shell {
  height: 100%;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.reader-toolbar {
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.page-info {
  font-size: 13px;
  min-width: 76px;
  text-align: center;
}
.colors {
  display: inline-flex;
  gap: 6px;
  align-items: center;
}
.swatch {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  border: 2px solid #cbd5e1;
  padding: 0;
  min-height: 0;
}
.swatch.picked {
  border-color: var(--navy);
  box-shadow: 0 0 0 2px #fff;
}
.mode-tip {
  color: var(--muted);
}
.reader-body {
  flex: 1;
  display: flex;
  gap: 14px;
  min-height: 0;
  position: relative;
}
.viewer-scroll {
  flex: 1;
  overflow: auto;
  background: #dce5ee;
  border-radius: 16px;
  padding: 18px;
  display: flex;
  justify-content: center;
  align-items: flex-start;
}
.page-stage {
  position: relative;
  width: min(100%, 900px);
  line-height: 0;
  box-shadow: 0 8px 30px rgba(6, 36, 62, 0.18);
  background: #fff;
}
.page-stage.drag {
  cursor: crosshair;
}
.page-stage img {
  width: 100%;
  height: auto;
  display: block;
  user-select: none;
}
.hl-box {
  position: absolute;
  border-radius: 3px;
  mix-blend-mode: multiply;
  opacity: 0.45;
  pointer-events: none;
}
.hl-preview {
  position: absolute;
  background: v-bind(hlColor);
  opacity: 0.5;
  border: 1px dashed var(--slate);
  pointer-events: none;
}
.note-pin {
  position: absolute;
  transform: translate(-4px, -4px);
  width: 26px;
  height: 26px;
  min-height: 0;
  padding: 0;
  border-radius: 50%;
  background: #fff;
  color: var(--navy);
  font-size: 12px;
  font-weight: 700;
  border: 1px solid var(--slate);
  cursor: pointer;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.2);
}
.notes-side {
  width: 290px;
  flex: none;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.notes-list {
  flex: 1;
  overflow: auto;
  gap: 10px;
}
.note-card {
  background: #fff;
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 10px;
  gap: 6px;
}
.note-card small {
  white-space: pre-wrap;
  word-break: break-word;
}
.note-card textarea {
  width: 100%;
}
.note-editor {
  background: var(--wash);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 10px;
  gap: 6px;
}
.note-editor textarea {
  width: 100%;
}
.inline-swatch {
  width: 36px;
  height: 14px;
  border-radius: 4px;
  border: none;
  display: inline-block;
}
.small-empty {
  font-size: 13px;
  padding: 16px 0;
}
.error-banner {
  flex-direction: column;
  align-items: flex-start;
}
.danger {
  color: var(--error);
  font-size: 13px;
}
.pdf-overlay {
  position: absolute;
  inset: 0;
  background: var(--canvas);
  z-index: 5;
  border-radius: 16px;
  padding: 12px;
  gap: 10px;
}
.pdf-overlay iframe {
  flex: 1;
  width: 100%;
  height: auto;
  border: 1px solid var(--line);
  border-radius: 12px;
}
</style>
