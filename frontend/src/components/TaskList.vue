<script setup>
import { computed, ref } from 'vue'
import { Plus, Check, Flag, CirclePlay, Trash2, ListChecks, ArrowUpRight } from 'lucide-vue-next'
import Modal from './Modal.vue'
import { api, confirmAction } from '@/api/request'
import { useAppStore } from '@/stores/app'
const props = defineProps({ compact: Boolean })
const app = useAppStore()
const priorities = { high: '高', medium: '中', low: '低' }
const draft = ref(null)
const conflict = ref(null)
const status = ref('')
const date = ref('')
const course = ref('')
const pending = ref(new Set())
const visible = computed(() => {
  const items = app.tasks.filter(
    (t) =>
      (status.value === '' || status.value === t.status) &&
      (!course.value || t.course_id === course.value) &&
      (!date.value || date.value === t.due_date),
  )
  return props.compact ? items.slice(0, 4) : items
})
function edit(t = {}) {
  if (!app.current) {
    app.stageForm = true
    return
  }
  conflict.value = null
  draft.value = {
    id: t.id,
    version: t.version,
    title: t.title || '',
    description: t.description || '',
    priority: t.priority || 'medium',
    due_date: t.id ? t.due_date : date.value || app.date,
    course_id: t.id ? t.course_id : course.value || null,
  }
}
async function save() {
  const { id, ...body } = draft.value
  body.due_date ||= null
  try {
    if (id) await api.patch('/tasks/' + id, body)
    else await api.post('/tasks', body)
  } catch (error) {
    if (error.code !== 40905 || !error.data?.current) throw error
    conflict.value = error.data.current
    await app.refresh()
    return false
  }
  draft.value = null
  await app.refresh()
}
async function toggle(t) {
  pending.value.add(t.id)
  try {
    Object.assign(t, await api.patch('/tasks/' + t.id + '/toggle', { version: t.version }))
    await app.refresh()
  } catch (error) {
    if (error.code === 40905) await app.refresh()
    else throw error
  } finally {
    pending.value.delete(t.id)
  }
}
async function remove(t) {
  if (!(await confirmAction('删除任务「' + t.title + '」？'))) return
  try {
    await api.delete('/tasks/' + t.id + '?version=' + t.version)
  } catch (error) {
    if (error.code === 40905) return app.refresh()
    throw error
  }
  if (app.selected === t.id && !app.session) app.selected = null
  await app.refresh()
}
</script>
<template>
  <section class="glass task-list">
    <div class="spread">
      <h2><ListChecks />{{ compact ? '近期任务' : '任务清单' }}</h2>
      <button class="soft" @click="edit()"><Plus />添加任务</button>
    </div>
    <div v-if="!compact" class="filters">
      <select aria-label="任务状态" v-model="status">
        <option value="">全部状态</option>
        <option :value="0">待办</option>
        <option :value="1">已完成</option>
      </select>
      <select aria-label="所属课程" v-model="course">
        <option value="">全部课程</option>
        <option v-for="c in app.courses" :key="c.id" :value="c.id">{{ c.name }}</option>
      </select>
      <input type="date" aria-label="截止日期" v-model="date" />
      <button v-if="date" class="link" @click="date = ''">清除日期</button>
    </div>
    <div v-for="t in visible" :key="t.id" class="row">
      <button
        class="tick"
        :class="{ done: t.status }"
        :aria-label="t.status ? '取消完成' : '完成任务'"
        :disabled="pending.has(t.id)"
        @click="toggle(t)"
      >
        <Check v-if="t.status" />
      </button>
      <button class="item-text" @click="edit(t)">
        <strong :class="{ strike: t.status }">{{ t.title }}</strong>
        <small
          >{{ t.course_name || '自主学习' }} ·
          {{ t.due_date === app.date ? '今天截止' : t.due_date || '无截止日期' }}</small
        >
      </button>
      <Flag
        v-if="!t.status"
        class="flag"
        :class="t.priority"
        :aria-label="priorities[t.priority] + '优先级'"
      />
      <button
        v-if="!t.status"
        class="icon"
        title="开始专注"
        :disabled="!!app.session || app.busy"
        @click="app.focus('start', t.id)"
      >
        <CirclePlay />
      </button>
      <button v-if="!compact" class="icon" title="删除任务" @click="remove(t)"><Trash2 /></button>
    </div>
    <div v-if="!visible.length" class="empty">
      <ListChecks />{{ app.current ? '暂无符合条件的任务' : '创建学习阶段后即可添加任务' }}
    </div>
    <RouterLink v-if="compact" class="more" to="/plan">查看全部任务<ArrowUpRight /></RouterLink>
    <Modal v-if="draft" :title="draft.id ? '编辑任务' : '添加任务'" :save="save" @close="draft = null">
      <aside v-if="conflict" class="version-warning" role="alert">
        <strong>任务已更新 · 你的草稿仍在下方</strong>
        <p>最新版本 {{ conflict.version }}　{{ conflict.title }} · {{ priorities[conflict.priority] }}
          · {{ conflict.due_date || '无截止日期' }} · {{ conflict.status ? '已完成' : '待办' }}</p>
        <p>{{ app.courses.find(c => c.id === conflict.course_id)?.name || '自主学习' }}　{{ conflict.description }}</p>
        <button type="button" class="soft" @click="edit(conflict)">改用最新内容</button>
        <button type="button" class="soft" @click="draft.version = conflict.version; conflict = null">保留草稿，核对后再保存</button>
      </aside>
      <label
        >任务名称<input
          v-model.trim="draft.title"
          maxlength="150"
          required
          placeholder="今天要完成什么？"
      /></label>
      <label
        >所属课程<select v-model="draft.course_id">
          <option :value="null">自主学习</option>
          <option v-for="c in app.courses" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select></label
      >
      <div class="pair">
        <label
          >优先级<select v-model="draft.priority">
            <option v-for="(v, k) in priorities" :key="k" :value="k">{{ v }}</option>
          </select></label
        >
        <label>截止日期<input type="date" v-model="draft.due_date" /></label>
      </div>
      <label>任务说明<textarea v-model="draft.description" rows="3" /></label>
    </Modal>
  </section>
</template>

<style scoped>
.version-warning { background:#fff6e5; color:#794800; padding:14px; border-radius:14px; overflow-wrap:anywhere }
.version-warning p { margin:6px 0; white-space:pre-wrap; max-height:110px; overflow:auto }
.version-warning button { margin:6px 6px 0 0 }
</style>
