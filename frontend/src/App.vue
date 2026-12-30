<script setup>
import { onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import {
  LayoutDashboard,
  BookOpen,
  ListChecks,
  Layers3,
  ChartNoAxesCombined,
  ChevronDown,
  GraduationCap,
  Plus,
  UserRound,
  Sparkles,
} from 'lucide-vue-next'
import { useAppStore } from '@/stores/app'
import { useAiStore } from '@/stores/ai'
import { api, mediaUrl, notify } from '@/api/request'
import Modal from '@/components/Modal.vue'
import Brand from '@/components/Brand.vue'
import AiSetupWizard from '@/components/ai/AiSetupWizard.vue'

const app = useAppStore()
const ai = useAiStore()
const route = useRoute()
const nav = [
  ['/', '学习概览', LayoutDashboard],
  ['/classroom', '随堂教室', BookOpen],
  ['/plan', '今日计划', ListChecks],
  ['/practice', '学测评估', Layers3],
  ['/growth', '成长足迹', ChartNoAxesCombined],
]
const grade = ref('大一')
const semester = ref('上学期')
const firstMonday = ref('')
const name = ref('')
watch(
  () => route.meta.public === false && !route.meta.management,
  (studentLayout) => {
    if (studentLayout && !app.ready) app.load()
  },
  { immediate: true },
)
watch(
  () => app.ready,
  (ok) => {
    if (ok) ai.fetchConfig().catch(() => {})
  },
  { immediate: true },
)
watch(
  () => app.stageForm,
  () => {
    firstMonday.value = ''
    name.value = ''
  },
)
const interval = setInterval(() => { if (!route.meta.management) app.tick() }, 1000)
function syncSession(event) {
  if (!route.meta.public && (event.key === 'sp_refresh' || event.key === null)) location.reload()
}
window.addEventListener('storage', syncSession)
onUnmounted(() => {
  clearInterval(interval)
  window.removeEventListener('storage', syncSession)
})
watch(
  () => app.left,
  (value) => {
    if (value === 0 && app.session && !app.paused) notify('专注时间到，请结束并保存记录')
  },
)
async function createStage() {
  const stage = await api.post('/stages', {
    grade: grade.value,
    semester: semester.value,
    name: name.value || grade.value + semester.value,
    first_monday: firstMonday.value,
    edu_level: app.user.edu_level,
  })
  app.stageForm = false
  await app.load()
  if (app.current?.id !== stage.id) await app.switchStage(stage.id)
}
function changeStage(event) {
  const id = event.target.value
  event.target.value = app.current.id
  if (id === 'new') app.stageForm = true
  else app.switchStage(id)
}
</script>
<template>
  <RouterView v-if="route.meta.public || route.meta.management" :key="route.path" />
  <template v-else-if="route.name">
    <header v-if="app.ready" class="top">
      <div class="wrap bar">
        <RouterLink to="/"><Brand /></RouterLink>
        <nav aria-label="主导航">
          <RouterLink v-for="[path, label, icon] in nav" :key="path" :to="path"
            ><component :is="icon" />{{ label }}</RouterLink
          >
        </nav>
        <div class="inline actions" v-if="app.ready">
          <button
            v-if="ai.config && ai.config.server_enabled"
            type="button"
            class="soft ai-chip"
            :data-state="ai.state"
            :aria-label="ai.chipText + '，设置 AI 学习助手'"
            :title="ai.chipText + '，设置 AI 学习助手'"
            @click="ai.openWizard()"
          >
            <Sparkles /><span>{{ ai.chipText }}</span>
          </button>
          <RouterLink
            to="/plan"
            v-if="app.session"
            class="timer-link"
            :class="{ urgent: app.left <= 60 }"
            >{{ app.clock }}</RouterLink
          >
          <label v-if="app.current" class="stage-switch">
            <GraduationCap /><span>{{ app.current.name }}</span
            ><ChevronDown />
            <select
              aria-label="切换阶段"
              :disabled="app.answering"
              :value="app.current.id"
              @change="changeStage"
            >
              <option
                v-for="s in app.stages.filter((s) => s.status === 'active')"
                :key="s.id"
                :value="s.id"
              >
                {{ s.name }}
              </option>
              <option value="new">新建阶段</option>
            </select>
          </label>
          <button v-else class="link" @click="app.stageForm = true"><Plus />创建阶段</button>
          <RouterLink to="/profile" class="avatar" aria-label="我的档案" title="我的档案">
            <img v-if="app.user.avatar" :src="mediaUrl(app.user.avatar)" alt="" />
            <template v-else-if="app.displayName">{{
              app.displayName[0].toUpperCase()
            }}</template><UserRound v-else />
          </RouterLink>
        </div>
      </div>
    </header>
    <main v-if="app.ready" :key="app.current?.id">
      <div v-if="!app.current && route.path !== '/'" class="wrap banner spread">
        先创建学习阶段，开始安排本学期的学习。<button class="primary" @click="app.stageForm = true">
          创建阶段
        </button>
      </div>
      <RouterView />
    </main>
    <div v-else class="empty" role="status">
      <button v-if="app.failed" class="primary" @click="app.load">加载失败，重新连接</button>
      <span v-else>正在加载学程…</span>
    </div>
    <Modal
      v-if="app.stageForm"
      title="新建学习阶段"
      submit="创建并切换"
      :save="createStage"
      @close="app.stageForm = false"
    >
      <div class="pair">
        <label
          >年级<select v-model="grade">
            <option
              v-for="g in ['大一', '大二', '大三', '大四', '大五', '研一', '研二', '研三']"
              :key="g"
            >
              {{ g }}
            </option>
          </select></label
        >
        <label
          >学期<select v-model="semester">
            <option>上学期</option>
            <option>下学期</option>
          </select></label
        >
      </div>
      <label>阶段名称<input v-model.trim="name" :placeholder="grade + semester" maxlength="64" /></label>
      <label>第一教学周的周一<input type="date" required min="1900-01-01" step="7" v-model="firstMonday" /></label>
      <small>按校历选择第一周的周一。添加课程后，系统会按最后一个有课的教学周推算课表结束日。</small>
    </Modal>
    <AiSetupWizard />
  </template>
</template>

<style scoped>
.ai-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  padding: 6px 12px;
  min-height: 36px;
  position: relative;
}
.ai-chip[data-state='invalid']::after {
  content: '';
  width: 8px;
  height: 8px;
  background: var(--error);
  border-radius: 50%;
  position: absolute;
  top: 1px;
  right: 2px;
  box-shadow: 0 0 0 2px white;
}
.ai-chip[data-state='active'] { color: var(--success); }
</style>
