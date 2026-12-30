<script setup>
import { computed, onUnmounted, ref, watch } from 'vue'
import {
  Plus,
  Pencil,
  Trash2,
  Download,
  Upload,
  FileText,
  BookOpen,
  CalendarDays,
} from 'lucide-vue-next'
import { api, confirmAction, mediaUrl, uploadData, warn } from '@/api/request'
import { useAppStore, weekdays } from '@/stores/app'
import Modal from '@/components/Modal.vue'
import CourseReader from '@/components/CourseReader.vue'
import { formatWeekRange, lessonsForWeek } from '@/utils/weeks'

const app = useAppStore()
const readerResource = ref()
const importOpen = ref(false)
const importForm = ref({ stage_id: null, file: null })
const importReport = ref(null)

function openImportSchedule() {
  if (!app.current) {
    app.stageForm = true
    return
  }
  importForm.value = { stage_id: app.current?.id || null, file: null }
  importOpen.value = true
}

async function saveScheduleImport() {
  const f = importForm.value.file
  if (!f) throw new Error('请选择 .xls 或 .xlsx 课表文件')
  importReport.value = await api.post('/schedules/import', uploadData(f, { stage_id: importForm.value.stage_id }), {
    timeout: 60000,
  })
  importOpen.value = false
  await app.refresh()
}

async function downloadImportTemplate() {
  const blob = await api.download('/schedules/import-template')
  const url = URL.createObjectURL(new Blob([blob]))
  const a = document.createElement('a')
  a.href = url
  a.download = '课表导入标准模板.xlsx'
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 3000)
}
const tab = ref('课程表')
const week = ref('')
const list = ref(false)
const lessons = computed(() => lessonsForWeek(week.value, app.schedules))
const course = ref()
const lesson = ref()
const resource = ref()
const file = ref()
const materials = ref([])
const scope = ref('all')
const filter = ref('')
const preview = ref()
const archived = ref(new Set())
let version = 0
async function loadFiles() {
  if (tab.value !== '课堂资料') return
  const id = ++version
  const rows = await api.get('/resources', { scope: scope.value, course_id: filter.value || undefined })
  if (id !== version) return
  const other = app.stages.filter((s) => s.status === 'archived')
  const sets = await Promise.all(other.map((s) => api.get('/courses', { stage_id: s.id })))
  if (id === version) {
    archived.value = new Set(sets.flat().map((c) => c.id))
    materials.value = rows
  }
}
watch([tab, scope, filter], loadFiles)
function editCourse(c = {}) {
  if (!app.current) {
    app.stageForm = true
    return
  }
  course.value = {
    id: c.id,
    name: c.name || '',
    teacher: c.teacher || '',
    credit: c.credit || 0,
    progress: c.progress || 0,
  }
}
async function saveCourse() {
  const { id, ...data } = course.value
  if (id) await api.patch('/courses/' + id, data)
  else await api.post('/courses', { ...data, stage_id: app.current.id, color: '#6998C3' })
  course.value = null
  await app.refresh()
}
function addLesson() {
  if (!app.courses.length) {
    editCourse()
    return
  }
  lesson.value = {
    course_id: app.courses[0].id,
    weekday: app.weekday,
    start_time: '08:00',
    end_time: '09:40',
    week_start: 1,
    week_end: 16,
    location: '',
  }
}
async function saveLesson() {
  await api.post('/schedules', lesson.value)
  lesson.value = null
  await app.refresh()
}
async function remove(type, id) {
  const message = {
    courses: '删除课程将同时删除课表安排，保留资料文件。',
    schedules: '确定移除本次排课？',
    resources: '删除资料将同时删除文件。',
  }
  if (!(await confirmAction(message[type]))) return
  await api.delete('/' + type + '/' + id)
  if (type === 'courses') filter.value = ''
  await Promise.all([app.refresh(), loadFiles()])
}
function courseFiles(id) {
  filter.value = id
  scope.value = 'all'
  tab.value = '课堂资料'
}
function editFile(r = {}) {
  file.value = null
  resource.value = {
    id: r.id,
    title: r.title || '',
    category: r.category || '',
    course_id: r.id ? r.course_id : filter.value || null,
  }
}
async function saveFile() {
  const { id, ...data } = resource.value
  if (id) await api.patch('/resources/' + id, data)
  else await api.post('/resources', uploadData(file.value, data, 100), { timeout: 180000 })
  resource.value = null
  scope.value = 'mine'
  filter.value = ''
  await Promise.all([app.refresh(), loadFiles()])
}
function closePreview() {
  if (preview.value) URL.revokeObjectURL(preview.value.src)
  preview.value = null
}
onUnmounted(closePreview)
async function openFile(r) {
  if (r.file_type === 'pdf') {
    readerResource.value = r
    return
  }
  try {
    const response = await fetch(mediaUrl(r.url))
    if (!response.ok) throw new Error()
    const content = await response.blob()
    const pdf = r.file_type === 'pdf'
    const src = URL.createObjectURL(
      content.slice(0, content.size, pdf ? 'application/pdf' : 'image/' + r.file_type),
    )
    closePreview()
    preview.value = { ...r, src, pdf }
  } catch {
    warn('预览失败，请尝试下载文件')
  }
}
</script>
<template>
  <div class="wrap page stack">
    <div class="spread">
      <h1>随堂教室</h1>
      <div class="tabs">
        <button
          v-for="t in ['课程表', '我的课程', '课堂资料']"
          :key="t"
          :class="{ active: tab === t }"
          @click="tab = t"
        >
          {{ t }}
        </button>
      </div>
    </div>
    <section v-if="tab === '课程表'" class="glass">
      <div class="spread">
        <h2><CalendarDays />每周安排</h2>
        <div class="filters">
          <select v-model="week" aria-label="周次">
            <option value="">全部周次</option>
            <option v-for="n in 60" :key="n" :value="n">第 {{ n }} 周</option>
          </select>
          <button class="soft" @click="list = !list">{{ list ? '周视图' : '列表' }}</button>
          <button type="button" class="soft" @click="openImportSchedule"><Upload />导入课表</button>
          <button class="primary" @click="addLesson">
            <Plus />{{ app.courses.length ? '添加排课' : '新建课程' }}
          </button>
        </div>
      </div>
      <div class="schedule" :class="{ list }">
        <div v-for="(day, i) in weekdays" :key="day">
          <b :class="{ today: i === app.weekday - 1 }">{{ day }}</b>
          <article v-for="l in lessons.filter((l) => l.weekday === i + 1)" :key="l.id">
            <strong>{{ l.course_name }}</strong>
            <small>{{ l.start_time }}–{{ l.end_time }}</small
            ><small>{{ l.location }} {{ l.teacher }}</small>
            <div class="spread">
              <small>{{ formatWeekRange(l) }}</small
              ><button class="icon" title="删除排课" @click="remove('schedules', l.id)">
                <Trash2 />
              </button>
            </div>
          </article>
        </div>
      </div>
      <div v-if="!lessons.length" class="empty">暂无排课</div>
    </section>
    <template v-else-if="tab === '我的课程'">
      <div class="spread">
        <h2><BookOpen />本学期 · {{ app.courses.length }} 门</h2>
        <button class="primary" @click="editCourse()"><Plus />新建课程</button>
      </div>
      <div class="tiles">
        <section v-for="c in app.courses" :key="c.id" class="glass stack">
          <div class="spread">
            <h2>{{ c.name }}</h2>
            <div class="inline">
              <button class="icon" title="编辑课程" @click="editCourse(c)"><Pencil /></button
              ><button class="icon" title="删除课程" @click="remove('courses', c.id)"><Trash2 /></button>
            </div>
          </div>
          <small
            >{{ c.teacher || '未填写教师' }} · {{ c.credit }} 学分 · {{ c.schedule_count }} 次排课</small
          >
          <div>
            <div class="spread">
              学习进度 <b>{{ c.progress }}%</b>
            </div>
            <progress max="100" :value="c.progress" />
          </div>
          <button
            class="soft"
            @click="courseFiles(c.id)"
          >
            查看资料（{{ c.resource_count }}）
          </button>
        </section>
      </div>
    </template>
    <section class="glass" v-else>
      <div class="spread">
        <div class="filters">
          <select v-model="scope" aria-label="资料来源">
            <option value="all">全部资料</option>
            <option value="public">公共资料</option>
            <option value="mine">我的资料</option>
          </select>
          <select v-model="filter" aria-label="课程">
            <option value="">全部课程</option>
            <option v-for="c in app.courses" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
        </div>
        <button class="primary" @click="editFile()"><Upload />上传资料</button>
      </div>
      <div class="row" v-for="r in materials" :key="r.id">
        <FileText />
        <div class="item-text">
          <strong>{{ r.title }}</strong
          ><small
            ><template v-if="r.course_name">{{ r.course_name }} · </template
            >{{ r.public ? '公共' : archived.has(r.course_id) ? '已归档' : '个人' }} ·
            {{ r.category || r.file_type }} · {{ Math.ceil(r.file_size / 1024) }} KB</small
          >
        </div>
        <button
          v-if="['pdf', 'ppt', 'pptx'].includes(r.file_type)"
          type="button"
          class="soft"
          title="页图阅读、打字/荧光批注与 AI 答疑"
          @click="readerResource = r"
        >
          阅读批注
        </button>
        <button
          v-if="['pdf', 'jpg', 'jpeg', 'png', 'gif'].includes(r.file_type)"
          class="link"
          @click="openFile(r)"
        >
          预览
        </button>
        <a
          :href="mediaUrl(r.url)"
          :download="r.title.endsWith('.' + r.file_type) ? r.title : r.title + '.' + r.file_type"
          class="icon"
          title="下载"
          ><Download
        /></a>
        <template v-if="!r.public && !archived.has(r.course_id)">
          <button class="icon" title="编辑资料" @click="editFile(r)"><Pencil /></button>
          <button class="icon" title="删除资料" @click="remove('resources', r.id)"><Trash2 /></button>
        </template>
      </div>
      <div class="empty" v-if="!materials.length">暂无资料</div>
    </section>
    <Modal
      v-if="course"
      :title="course.id ? '编辑课程' : '新建课程'"
      :save="saveCourse"
      @close="course = null"
    >
      <label>课程名称<input required v-model.trim="course.name" /></label>
      <label>授课教师<input v-model.trim="course.teacher" /></label>
      <div class="pair">
        <label
          >学分<input type="number" min="0" max="99.9" step=".1" required v-model.number="course.credit"
        /></label>
        <label
          >学习进度（%）<input type="number" min="0" max="100" required v-model.number="course.progress"
        /></label>
      </div>
    </Modal>
    <Modal v-if="lesson" title="添加排课" :save="saveLesson" @close="lesson = null">
      <label
        >课程<select v-model="lesson.course_id">
          <option v-for="c in app.courses" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select></label
      >
      <div class="pair">
        <label
          >星期<select v-model="lesson.weekday">
            <option v-for="(day, i) in weekdays" :key="day" :value="i + 1">{{ day }}</option>
          </select></label
        >
        <label>上课地点<input v-model.trim="lesson.location" /></label>
      </div>
      <div class="pair">
        <label>开始时间<input required type="time" v-model="lesson.start_time" /></label
        ><label>结束时间<input required type="time" v-model="lesson.end_time" /></label>
      </div>
      <div class="pair">
        <label
          >起始周<input
            required
            type="number"
            min="1"
            max="60"
            v-model.number="lesson.week_start" /></label
        ><label
          >结束周<input
            required
            type="number"
            :min="lesson.week_start"
            max="60"
            v-model.number="lesson.week_end"
        /></label>
      </div>
    </Modal>
    <Modal
      v-if="resource"
      :title="resource.id ? '编辑资料' : '上传资料'"
      :save="saveFile"
      @close="resource = null"
    >
      <label v-if="!resource.id"
        >文件（最大 100 MB）<input
          type="file"
          required
          accept=".pdf,.doc,.docx,.ppt,.pptx,.xlsx,.txt,.png,.jpg,.jpeg,.gif,.json"
          @change="file = $event.target.files[0]"
      /></label>
      <label
        >资料标题<input
          v-model.trim="resource.title"
          :required="!!resource.id"
          maxlength="150"
          placeholder="默认使用原文件名"
      /></label>
      <label>类别<input v-model.trim="resource.category" maxlength="64" /></label>
      <label
        >关联课程<select v-model="resource.course_id">
          <option :value="null">不关联</option>
          <option v-for="c in app.courses" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select></label
      >
    </Modal>
    <Modal v-if="preview" wide :title="preview.title" @close="closePreview">
      <img class="preview" :src="preview.src" alt="资料预览" />
      <a class="soft" :href="mediaUrl(preview.url)" download>下载文件</a>
    </Modal>
    <CourseReader v-if="readerResource" :resource="readerResource" @close="readerResource = null" />
    <Modal
      v-if="importOpen"
      title="导入学期课表（.xls / .xlsx）"
      submit="开始导入"
      :save="saveScheduleImport"
      @close="importOpen = false"
    >
      <p>支持学校教务系统导出的 .xls 课表或下方标准模板；自动创建缺失课程，时间冲突或重复行跳过并生成报告。</p>
      <label>
        导入到学习阶段
        <select v-model="importForm.stage_id" required>
          <option v-for="s in app.stages.filter((s) => s.status === 'active')" :key="s.id" :value="s.id">
            {{ s.name }}
          </option>
        </select>
      </label>
      <label>
        课表文件
        <input type="file" required accept=".xls,.xlsx" @change="importForm.file = $event.target.files[0]" />
      </label>
      <button type="button" class="link" @click="downloadImportTemplate">下载标准 Excel 导入模板</button>
    </Modal>
    <Modal
      v-if="importReport"
      :title="'课表导入报告（成功 ' + importReport.created + ' 条）'"
      submit="完成"
      :save="() => (importReport = null)"
      @close="importReport = null"
    >
      <p>
        新增排课 {{ importReport.created }} 条，自动新建课程 {{ importReport.courses_created }} 门；跳过重复
        {{ importReport.skipped_duplicate }} 条，跳过冲突 {{ importReport.skipped_conflict }} 条，解析失败
        {{ importReport.failed }} 条。<span v-if="importReport.term_text">（文件学年学期：{{ importReport.term_text }}）</span>
      </p>
      <div v-if="importReport.errors?.length" class="scroll stack">
        <small v-for="(e, i) in importReport.errors" :key="i">
          第 {{ e.row }} 行{{ e.weekday ? '（周' + e.weekday + '）' : '' }}：{{ e.reason }}
        </small>
      </div>
      <p v-else>全部排课均已成功导入，无跳过项。</p>
    </Modal>
  </div>
</template>
