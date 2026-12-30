<script setup>
import { ref } from 'vue'
import Modal from './Modal.vue'
import { focusLength, maxMinutes } from '@/utils/focus'
import { Timer, Play, Pause, Square } from 'lucide-vue-next'
import { useAppStore } from '@/stores/app'
import { confirmAction } from '@/api/request'
const app = useAppStore()
const editing = ref(false)
const duration = ref(25)
function setMinutes(value) {
  if (app.busy || app.session) return
  if (!focusLength(value, 0)) throw new Error('请输入 1 至 180 的整数')
  app.minutes = Number(value)
  localStorage.setItem('sp_minutes_' + app.user.id, String(value))
}
async function abandon() {
  if (await confirmAction('放弃后本次学习时长将不计入统计。', '放弃')) await app.focus('abandon')
}
</script>
<template>
  <section class="focus glass">
    <div class="spread">
      <h2><Timer />专注计时</h2>
      <div class="pills" v-if="!app.session">
        <button
          v-for="n in [15, 25, 45]"
          :key="n"
          :class="{ active: app.minutes === n }"
          :disabled="app.busy"
          @click="setMinutes(n)"
        >
          {{ n }} 分
        </button>
        <button :class="{ active: ![15,25,45].includes(app.minutes) }" :disabled="app.busy"
          @click="duration = app.minutes; editing = true">自定</button>
      </div>
      <span v-else>{{ app.paused ? '已暂停' : app.left ? '专注中' : '时间到' }}</span>
    </div>
    <div class="dial" :style="{ '--angle': (360 * app.left) / (app.minutes * 60) + 'deg' }">
      <b>{{ app.clock }}</b>
      <span v-if="app.session">{{
        app.session.task_title || app.tasks.find((t) => t.id === app.selected)?.title || '自由专注'
      }}</span>
      <select v-else v-model="app.selected" aria-label="关联任务" :disabled="app.busy">
        <option :value="null">自由专注</option>
        <option v-for="t in app.tasks.filter((t) => !t.status)" :key="t.id" :value="t.id">
          {{ t.title }}
        </option>
      </select>
    </div>
    <button v-if="!app.session" class="primary" :disabled="app.busy" @click="app.focus('start')">
      <Play fill="currentColor" />开始专注
    </button>
    <div v-else class="inline">
      <button class="link" :disabled="app.busy" @click="abandon">放弃</button>
      <button
        v-if="app.left"
        class="soft"
        :disabled="app.busy"
        @click="app.focus(app.paused ? 'resume' : 'pause')"
      >
        <Play v-if="app.paused" /><Pause v-else />{{ app.paused ? '继续' : '暂停' }}
      </button>
      <button class="primary" :disabled="app.busy" @click="app.focus('finish')"><Square />结束</button>
    </div>
  </section>
  <Modal v-if="editing" title="自定义专注时长" submit="确定" :save="() => setMinutes(duration)" @close="editing=false">
    <label>专注时长（分钟）<input type="number" min="1" :max="maxMinutes" step="1" v-model.number="duration" required /></label>
    <small>1–{{ maxMinutes }} 分钟，在这台电脑上记住上次选择。</small>
  </Modal>
</template>
