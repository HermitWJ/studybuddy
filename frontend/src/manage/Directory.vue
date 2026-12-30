<script setup>
import { computed, inject, onMounted, ref, watch } from 'vue'
import { Plus, ArrowUpRight, ChevronLeft, ChevronRight, Pencil, Search } from 'lucide-vue-next'
import BulkImport from './BulkImport.vue'
import Modal from '@/components/Modal.vue'
import { api, notify, warn } from '@/api/request'
import { types, codes, kinds, levels, matching, resourceLinks, statuses } from './model'
const props = defineProps({ users: Boolean, intent: Object })
const emit = defineEmits(['consumed'])
onMounted(() => emit('consumed'))
const { data, reload } = inject('management')
const busy = ref(false)
const query = props.intent
const q = ref(typeof query.q === 'string' ? query.q : '')
const kind = ref(kinds.includes(query.kind) ? query.kind : '')
const state = ref(query.status === 0 ? '0' : '')
const role = ref('')
const page = ref(1)
const selected = ref([])
const draft = ref(null)
const importing = ref(null)
function startImport(item) {
  importing.value = {
    type: (item?.kind || kind.value) === kinds[1] ? 'question' : 'book',
    id: item?.kind === kinds[0] ? item.id : null,
    title: item?.kind === kinds[0] && !item.id ? item.title : '',
  }
}
const size = 8
const actions = ['退回草稿','上架','下架']
const accounts = computed(() => data.users.map(u => ({
  ...u, role: u.role === 'admin' ? '管理员' : '学生', level: levels[codes.indexOf(u.level)],
})))
const resources = computed(() => data.resources.map(r => ({
  ...r, kind: kinds[types.indexOf(r.kind)], level: levels[codes.indexOf(r.level)],
})))
const rows = computed(() => {
  if (props.users) return matching(accounts.value,q.value,['name','username']).filter(r =>
    (!role.value || r.role === role.value) &&
    (!state.value || +r.active === +state.value))
  return matching(resources.value,q.value,['title']).filter(r =>
    (!kind.value || r.kind === kind.value) &&
    (!state.value || r.status === +state.value))
})
const pages = computed(() => Math.max(1, Math.ceil(rows.value.length / size)))
const visible = computed(() => rows.value.slice((page.value-1)*size,page.value*size))
const all = computed(() => visible.value.length > 0 && visible.value.every(r=>selected.value.includes(r.id)))
const backend = computed(() => {
  if (props.users) return '/admin/users/user/'
  return kind.value ? resourceLinks[kinds.indexOf(kind.value)] + '?owner_id__isnull=True' : '/admin/'
})
function clear() {
  q.value = role.value = kind.value = state.value = ''
}
watch([q,kind,role,state], () => { page.value = 1; selected.value = [] })
watch(page, () => { selected.value = [] })
watch(pages, n => { page.value = Math.min(n,page.value) })
function changeKind() {
  Object.assign(draft.value, { detail:'', words:'', fileName:'', file:null })
}
function attach(event) {
  const file = event.target.files[0]
  if (!file) return
  if (file.size > 100 * 1024 ** 2 || !/\.(pdf|pptx?|docx?|xlsx|txt|png|jpe?g|gif|json)$/i.test(file.name)) {
    draft.value.file = null
    draft.value.fileName = ""
    event.target.value = ''
    event.target.setCustomValidity('请选择支持的格式，文件大小不能超过 100 MB')
    event.target.reportValidity()
    return
  }
  event.target.setCustomValidity('')
  draft.value.file = file
  draft.value.fileName = file.name
  draft.value.title ||= file.name.replace(/\.[^.]+$/, '').slice(0,140)
}
function add() {
  draft.value = {kind:kind.value || kinds[0], level:levels[0], title:'', detail:'', status:0, uses:0}
}
function edit(row) {
  draft.value = {...row}
}
const initial = !props.users && resources.value.find(r=>r.id === query.edit)
if (initial) edit(initial)
async function save() {
  const item = draft.value
  const edu_level = codes[levels.indexOf(item.level)]
  if (props.users) {
    await api.patch('/manage/users/' + item.id, {
      role: item.role === '管理员' ? 'admin' : 'student',
      is_active: item.active, edu_level, version: item.version,
    })
  } else {
    const type = types[kinds.indexOf(item.kind)]
    const body = new FormData()
    body.set('title', item.title)
    body.set('detail', item.detail || '')
    body.set('status', String(item.status))
    body.set('edu_level', edu_level)
    if (item.words) body.set('words', item.words)
    if (item.file) body.set('file', item.file)
    const url = '/manage/resources/' + type
    if (item.id) {
      body.set('version', item.version)
      await api.put(url + '/' + item.id.split(':')[1], body)
    } else {
      await api.post(url, body, { timeout: 180000 })
      clear()
      page.value = 1
    }
  }
  selected.value = []
  notify('已保存到数据库')
  await reload()
}
async function publish(status) {
  if (busy.value) return
  busy.value = true
  try {
    const ids = [...selected.value]
    const versions = Object.fromEntries(data.resources.filter(r => ids.includes(r.id)).map(r => [r.id, r.version]))
    const changed = await api.post('/manage/publish', { ids, status, versions })
    selected.value = []
    notify(changed.length ? '已更新 ' + changed.length + ' 项资源' : '所选资源已处于该状态')
    await reload()
  } catch (error) {
    if (error.code === 40905) { selected.value = []; await reload() }
    if (!error.reported) warn(error.message)
  } finally { busy.value = false }
}
</script>

<template>
  <section class="mg-box mg-directory">
    <div class="mg-line">
      <h2 v-if="users">平台账号</h2>
      <div v-else class="mg-switch">
        <button v-for="k in ['', ...kinds]" :key="k" :aria-pressed="kind===k" @click="kind=k">{{ k || '全部资源' }}</button>
      </div>
      <div class="mg-tools">
        <a :href="backend" target="_blank" rel="noopener" class="mg-text">原后台维护<ArrowUpRight /></a>
        <button v-if="!users && kind !== kinds[2]" class="soft" @click="startImport()">批量导入</button>
        <button v-if="!users" class="primary" @click="add"><Plus />新增资源</button>
      </div>
    </div>
    <div class="mg-tools mg-filters">
      <label><Search /><input v-model="q" type="search" :placeholder="users ? '搜索用户名或昵称' : '搜索资源标题'" /></label>
      <select v-if="users" aria-label="角色" v-model="role">
        <option value="">所有角色</option>
        <option>学生</option>
        <option>管理员</option>
      </select>
      <select aria-label="状态" v-model="state"><option value="">所有状态</option>
        <option v-for="(s,i) in users ? ['已停用','启用中'] : statuses" :key="s" :value="String(i)">{{ s }}</option>
      </select>
      <button class="mg-text" @click="clear">重置</button>
    </div>
    <div v-if="selected.length" class="mg-tools mg-bulk">
      已选 {{ selected.length }} 项
      <button v-for="i in [1,2,0]" :key="i" class="mg-text" :disabled="busy" @click="publish(i)">{{ actions[i] }}</button>
    </div>
    <table>
      <thead><tr>
        <th v-if="!users"><input type="checkbox" aria-label="全选本页" :checked="all" :disabled="!visible.length"
          :indeterminate="selected.length > 0 && !all" @change="selected=all ? [] : visible.map(r=>r.id)" /></th>
        <th>{{ users ? '昵称 / 用户名' : '资源标题' }}</th><th>{{ users ? '角色' : '类型' }}</th>
        <th>状态</th>
        <th>{{ users ? '注册 / 最近登录' : '更新日期' }}</th><th>操作</th>
      </tr></thead>
      <tbody><tr v-for="r in visible" :key="r.id">
        <td v-if="!users"><input type="checkbox" :aria-label="'选择 ' + r.title" v-model="selected" :value="r.id" /></td>
        <td><button class="mg-title-link" @click="edit(r)">{{ users ? r.name : r.title }}</button>
          <small v-if="users">@{{ r.username }}</small></td>
        <td>{{ users ? r.role : r.kind }}</td>
        <td><span class="mg-pill" :class="{ solid: users ? r.active : r.status===1 }">
          {{ users ? (r.active ? '启用中' : '已停用') : statuses[r.status] }}</span></td>
        <td>{{ r.date }}<small v-if="users">{{ r.lastLogin || '尚未登录' }}</small></td>
        <td><button class="mg-text" @click="edit(r)"><Pencil />{{ users ? '管理' : '编辑' }}</button></td>
      </tr></tbody>
    </table>
    <p v-if="!visible.length" class="empty">没有符合条件的记录</p>
    <footer class="mg-line">
      <small>共 {{ rows.length }} 条记录</small>
      <div class="mg-tools">
        <button class="icon" aria-label="上一页" :disabled="page===1" @click="page--"><ChevronLeft /></button>
        {{ page }} / {{ pages }}
        <button class="icon" aria-label="下一页" :disabled="page===pages" @click="page++"><ChevronRight /></button>
      </div>
    </footer>
    <BulkImport v-if="importing" :initial="importing" @close="importing=null" @imported="draft=null" />
    <Modal v-if="draft && !importing" :title="users ? '管理账号' : draft.id ? '编辑资源' : '新增资源'" :save="save"
      submit="保存修改" @close="draft=null">
      <template v-if="users">
        <h2>{{ draft.name }}<small>@{{ draft.username }}</small></h2>
        <label>账号角色<select v-model="draft.role"><option>学生</option><option>管理员</option></select></label>
        <label class="inline"><input type="checkbox" v-model="draft.active" />启用此账号</label>
      </template>
      <template v-else>
        <label>资源类型<select v-model="draft.kind" :disabled="!!draft.id" @change="changeKind">
          <option v-for="k in kinds" :key="k">{{ k }}</option></select></label>
        <button v-if="draft.kind !== kinds[2] && !draft.id" type="button" class="soft" @click="startImport(draft)">
          改用 CSV / Excel 批量导入
        </button>
        <label>{{ draft.kind===kinds[1] ? '题干' : '标题' }}
          <input v-model.trim="draft.title"
            :maxlength="draft.kind === kinds[0] ? 100 : draft.kind === kinds[1] ? 10000 : 150" required />
        </label>
        <label>{{ draft.kind===kinds[1] ? '参考答案' : '分类' }}
          <textarea v-model="draft.detail" :readonly="!!draft.qtype && draft.qtype !== 'essay'" />
          <small v-if="draft.kind===kinds[1]">
            {{ !draft.id ? '新建为简答题' : draft.qtype !== 'essay' ? '请在原后台修改该题型答案' : '' }}</small>
        </label>
        <button v-if="draft.kind === kinds[0] && draft.id" type="button" class="soft" @click="startImport(draft)">
          从表格追加单词
        </button>
        <label v-if="draft.kind === kinds[0]">追加词条或更正释义（保留未填写的已有单词）
          <textarea v-model="draft.words" rows="4" placeholder="每行一个词条，例如 focus 专注" maxlength="5000" />
        </label>
        <label v-if="draft.kind === kinds[2]">课件文件
          <input v-if="!draft.id" type="file" accept=".pdf,.ppt,.pptx,.doc,.docx,.xlsx,.txt,.png,.jpg,.jpeg,.gif,.json"
            @change="attach" />
          <small>{{ draft.fileName || '请选择 100 MB 以内的课件' }} · {{ draft.id ? '为保留已有批注，替换文件请新增课件' : '保存时上传' }}</small>
        </label>
        <label>发布状态<select v-model="draft.status">
          <option v-for="(s,i) in statuses" :key="s" :value="i">{{ s }}</option>
        </select></label>
        <a class="mg-text" :href="resourceLinks[kinds.indexOf(draft.kind)] + 'add/'" target="_blank" rel="noopener">
          在 Django 后台新增<ArrowUpRight /></a>
      </template>
      <small v-if="draft.level !== levels[0]">保留历史学段 · {{ draft.level }}</small>
      <small>{{ users ? '保存后权限立即生效。管理员可管理全部平台账号，请谨慎授权。' : '保存后立即生效。' }}</small>
    </Modal>
  </section>
</template>
