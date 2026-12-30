<script setup>
import { computed, onMounted, provide, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  LayoutGrid, Users, LibraryBig, Activity, ChartColumn, Database, LogOut,
  ChevronRight, PanelLeft, ShieldCheck, RefreshCw, ExternalLink, Search,
} from 'lucide-vue-next'
import Brand from '@/components/Brand.vue'
import Modal from '@/components/Modal.vue'
import { api, readHealth, signOut } from '@/api/request'
import { matching, kinds, types } from './model'
import Overview from './Overview.vue'
import Directory from './Directory.vue'
import Operations from './Operations.vue'
import Laboratory from './Laboratory.vue'
import './console.css'

defineProps({ user: { type: Object, required: true } })
const route = useRoute()
const router = useRouter()
const menu = [
  ['overview', '管理概览', LayoutGrid], ['users', '用户管理', Users],
  ['resources', '公共资源', LibraryBig], ['operations', '系统运行', Activity],
  ['statistics', '数据统计', ChartColumn], ['lab', '数据库实验室', Database],
]
const page = computed(() => menu.find(([id]) => id === route.query.view) || menu[0])
const view = computed(() => page.value[0])
const collapsed = ref(false)
const data = reactive({ users: [], resources: [], logs: [], calls: [], days: [], series: [[], []] })
const loaded = ref(false)
const loadError = ref('')
let seq = 0
async function reload() {
  const id = ++seq
  try {
    const snapshot = await api.get('/manage/dashboard')
    if (id !== seq) return
    Object.assign(data, snapshot)
    loaded.value = true
    loadError.value = ''
  } catch (error) {
    if (id !== seq) return
    loadError.value = error.message
    loaded.value = false
    finder.value = false
  }
}
const health = ref(null)
const checking = ref(false)
const finder = ref(false)
const query = ref('')
const results = computed(() => matching([
  ...menu.map(([view, title]) => ({view, title, label: '模块'})),
  ...data.resources.map(r => ({view:'resources', title:r.title, label:kinds[types.indexOf(r.kind)], q:r.title})),
  ...data.users.map(u => ({view:'users', title:u.name + ' · ' + u.username, label:'账号', q:u.username})),
], query.value, ['title', 'label']).slice(0, 8))
const intent = ref({})
const revision = ref(0)
async function go(id, params = {}) {
  finder.value = false
  if (view.value === id) {
    intent.value = params
    revision.value++
    return
  }
  intent.value = params
  await router.push({ path: '/manage', query: { view: id } })
}
async function refresh() {
  if (checking.value) return
  checking.value = true
  try {
    health.value = await readHealth()
  } catch {
    health.value = null
  } finally { checking.value = false }
}
const condition = computed(() => {
  if (checking.value) return '正在检测'
  if (!health.value) return '状态未知'
  return health.value.db && health.value.media_writable ? '服务正常' : '服务异常'
})
onMounted(() => { refresh(); reload() })
watch(view, () => { document.title = page.value[1] + ' · 学程管理中心' }, { immediate: true })
provide('management', { data, go, reload, health, refresh, checking })
</script>

<template>
  <div class="console" :class="{ compact: collapsed }">
    <aside class="mg-side">
      <RouterLink class="mg-logo" to="/manage" aria-label="管理概览"><Brand /></RouterLink>
      <div role="navigation" aria-label="管理模块" class="mg-links">
        <template v-for="([id, title, icon], i) in menu" :key="id">
          <small v-if="i === 0 || i === 1 || i === 5">{{ ['工作台', '平台管理'][i] || '数据库' }}</small>
          <button :class="{ chosen: view === id }" :title="title" :aria-current="view === id ? 'page' : undefined"
            @click="go(id)"><component :is="icon" /><span>{{ title }}</span></button>
        </template>
      </div>
      <div class="mg-side-foot">
        <div class="mg-person">
          <div class="mg-circle"><ShieldCheck /></div>
          <div><strong>{{ user.nickname || user.username }}</strong><small>@{{ user.username }}</small></div>
          <button title="退出管理账号" @click="signOut()"><LogOut /></button>
        </div>
      </div>
    </aside>
    <main class="mg-main">
      <header class="mg-top">
        <button title="切换侧栏" class="icon" @click="collapsed = !collapsed"><PanelLeft /></button>
        <span>管理中心</span><ChevronRight /><b>{{ page[1] }}</b>
        <button class="mg-search" :disabled="!loaded" @click="query = ''; finder = true"><Search />查找功能、资源或账号</button>
        <button class="mg-health" :class="{ danger: condition === '服务异常' }" title="重新检测服务" @click="refresh">
          <RefreshCw v-if="checking" /><span v-else></span>{{ condition }}
        </button>
        <a class="mg-backend" href="/admin/" target="_blank" rel="noopener" title="独立登录 Django 后台">
          Django 后台 <ExternalLink />
        </a>
      </header>
      <div class="mg-content">
        <div class="mg-heading">
          <h1>{{ page[1] }}</h1>
          <span v-if="view === 'lab'" class="mg-demo">专用样本 · 保留操作审计</span>
          <button v-else class="mg-text" @click="reload"><RefreshCw />刷新数据</button>
        </div>
        <p v-if="!loaded" class="empty" role="status">{{ loadError || '正在加载管理数据…' }}</p>
        <Overview v-else-if="view === 'overview' || view === 'statistics'" :key="view" :stats="view === 'statistics'" />
        <Directory v-else-if="view === 'users' || view === 'resources'"
          :key="view + revision" :users="view === 'users'" :intent="intent" @consumed="intent = {}" />
        <Operations v-else-if="view === 'operations'" />
        <Laboratory v-else :database="data.database" />
      </div>
    </main>
    <Modal v-if="finder" title="快速查找" @close="finder = false">
      <input v-model="query" placeholder="输入模块、资源名称或账号" autofocus aria-label="查找管理内容" />
      <button v-for="(r,i) in results" :key="i" class="mg-found" type="button"
        @click="go(r.view, { q:r.q })">{{ r.title }}<small>{{ r.label }}</small><ChevronRight /></button>
      <p v-if="!results.length">没有匹配结果</p>
    </Modal>
  </div>
</template>
