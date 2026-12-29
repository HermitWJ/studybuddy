<script setup>
import { ref } from 'vue'
import { UserRound, Plus, Pencil, Archive, GraduationCap, Target, LogOut, Camera, Sparkles } from 'lucide-vue-next'
import { useAppStore } from '@/stores/app'
import { useAiStore } from '@/stores/ai'
import { api, mediaUrl, signOut, confirmAction, uploadData, warn, notify } from '@/api/request'
import Modal from '@/components/Modal.vue'
const app = useAppStore()
const ai = useAiStore()
const profile = ref()
const goal = ref()
const history = ref()
function edit() {
  const { nickname, grade, major } = app.user
  profile.value = { nickname, grade, major, setting: { ...app.setting } }
}
async function update() {
  const data = profile.value
  data.setting.remind_time ||= null
  const result = await api.put('/users/me', data)
  app.user = result.user
  app.setting = result.setting
  notify('档案已更新')
}
async function avatar(event) {
  const file = event.target.files[0]
  event.target.value = ''
  if (!file) return
  try {
    app.user.avatar = (await api.post('/users/avatar', uploadData(file))).avatar
  } catch (e) {
    if (!e.reported) warn(e.message)
  }
}
async function saveGoal() {
  await api.put('/stages/' + app.current.id + '/goal', goal.value)
  goal.value = null
  await app.refresh()
}
async function archive(s) {
  if (
    !(await confirmAction(
      '「' + s.name + '」归档后只可查看，无法重新激活。正在计时的专注会结算，暂停中的专注会被放弃。',
      '归档',
    ))
  )
    return
  await api.post('/stages/' + s.id + '/archive')
  await app.load()
}
async function review(s) {
  const [tasks, courses, lessons, sessions, papers, goals] = await Promise.all([
    ...['tasks', 'courses', 'schedules', 'focus-sessions', 'papers'].map((p) =>
      api.get('/' + p, { stage_id: s.id }),
    ),
    api.get('/stages/' + s.id + '/goal'),
  ])
  history.value = {
    name: s.name,
    goals,
    groups: {
      课程: courses.map((c) => c.name + ' · ' + c.progress + '%'),
      课表: lessons.map(
        (l) => l.course_name + ' · 周' + l.weekday + ' ' + l.start_time + ' ' + l.location,
      ),
      任务: tasks.map((t) => t.title + (t.status ? ' · 已完成' : ' · 未完成')),
      专注: sessions.map((f) => f.start_time + ' · ' + f.duration_min + ' 分钟'),
      试卷: papers.map((p) => p.title + ' · ' + (p.score ?? '草稿')),
    },
  }
}
</script>
<template>
  <div class="wrap page stack">
    <div class="spread">
      <h1>我的档案</h1>
      <button class="link" @click="signOut()"><LogOut />退出登录</button>
    </div>
    <div class="columns">
      <section class="glass stack">
        <div class="spread">
          <h2><UserRound />个人名片</h2>
          <button class="soft" @click="edit"><Pencil />编辑档案</button>
        </div>
        <div class="inline">
          <label class="avatar big" title="更换头像">
            <img v-if="app.user.avatar" :src="mediaUrl(app.user.avatar)" alt="" />
            <Camera v-else /><input
              hidden
              type="file"
              aria-label="更换头像"
              accept=".png,.jpg,.jpeg,.gif"
              @change="avatar"
            />
          </label>
          <div>
            <h2>{{ app.displayName }}</h2>
            <small
              >@{{ app.user.username }} · {{ app.user.major || '未填写专业' }}
              {{ app.user.grade }}</small
            >
          </div>
        </div>
        <a v-if="app.user.role === 'admin'" class="link" href="/admin/" target="_blank" rel="noopener"
          >管理公共内容</a
        >
      </section>
      <section class="glass stack">
        <div class="spread">
          <h2><Target />阶段目标</h2>
          <button class="soft" :disabled="!app.current" @click="goal = { ...app.stats.goal }">
            <Pencil />设置目标
          </button>
        </div>
        <div class="spread">
          <div
            v-for="[label, key, unit] in [
              ['目标分', 'target_score', '分'],
              ['每周专注', 'weekly_minutes', '分钟'],
              ['掌握词汇', 'vocab_goal', '词'],
            ]"
            :key="key"
          >
            <small>{{ label }}</small><b>{{ app.stats.goal[key] }} {{ unit }}</b>
          </div>
        </div>
      </section>
    </div>
    <section class="glass stack" v-if="ai.config && ai.config.server_enabled">
      <div class="spread">
        <h2><Sparkles />AI 学习助手</h2>
        <button class="soft" @click="ai.openWizard()"><Pencil />AI 接入设置</button>
      </div>
      <div class="spread">
        <div>
          <b>{{ ai.chipText }}</b>
          <small v-if="ai.config.configured">
            　{{ ai.config.provider }} · {{ ai.config.model }} · {{ ai.config.key_mask }} · 今日剩余
            {{ ai.config.quota?.remaining ?? 0 }} 次
          </small>
          <small v-else>　尚未填写 API Key，可在向导内查看 DeepSeek / 智谱免费额度领取指引</small>
        </div>
      </div>
    </section>
    <section class="glass">
      <div class="spread">
        <h2><GraduationCap />学习阶段</h2>
        <button class="primary" @click="app.stageForm = true"><Plus />新建阶段</button>
      </div>
      <div v-for="s in app.stages" :key="s.id" class="row">
        <div class="item-text">
          <strong>{{ s.name }}</strong
          ><small>
            {{ s.grade }} · {{ s.semester }}
            {{ s.first_monday ? '· 第一周周一 ' + s.first_monday : '· 未设置教学周' }}
          </small>
        </div>
        <template v-if="s.status === 'active'">
          <span v-if="s.id === app.current?.id" class="tag">当前阶段</span>
          <button v-else class="soft" @click="app.switchStage(s.id)">切换</button>
          <button class="icon" title="归档" @click="archive(s)"><Archive /></button>
        </template>
        <button v-else class="link" @click="review(s)">查看归档</button>
      </div>
      <div v-if="!app.stages.length" class="empty">暂未创建阶段</div>
    </section>
    <Modal v-if="profile" title="编辑档案" :save="update" @close="profile = null">
      <label>昵称<input v-model.trim="profile.nickname" maxlength="64" /></label>
      <div class="pair">
        <label>专业<input v-model.trim="profile.major" /></label
        ><label>年级<input v-model.trim="profile.grade" /></label>
      </div>
      <label
        >默认每周学习目标（分钟）<input
          type="number"
          min="0"
          required
          v-model.number="profile.setting.weekly_goal_min"
      /></label>
      <label>提醒时间<input type="time" v-model="profile.setting.remind_time" /></label>
      <label class="inline"
        ><input type="checkbox" v-model="profile.setting.notify_enabled" />保存提醒偏好</label
      >
    </Modal>
    <Modal v-if="goal" title="设置阶段目标" :save="saveGoal" @close="goal = null">
      <label
        >目标分<input type="number" min="0" max="1000" required v-model.number="goal.target_score"
      /></label>
      <label
        >每周专注（分钟）<input
          type="number"
          min="0"
          max="100000"
          required
          v-model.number="goal.weekly_minutes"
      /></label>
      <label
        >掌握词汇（词）<input
          type="number"
          min="0"
          max="1000000"
          required
          v-model.number="goal.vocab_goal"
      /></label>
    </Modal>
    <Modal v-if="history" :title="history.name + ' · 已归档'" @close="history = null">
      <p>
        目标分 {{ history.goals.target_score }} · 每周 {{ history.goals.weekly_minutes }} 分钟 ·
        {{ history.goals.vocab_goal }} 词
      </p>
      <details v-for="(group, label) in history.groups" :key="label">
        <summary>{{ label }}（{{ group.length }}）</summary>
        <p v-for="(line, i) in group" :key="i">{{ line }}</p>
      </details>
    </Modal>
  </div>
</template>
