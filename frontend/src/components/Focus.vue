<script setup>
import { Timer, Play, Pause, Square } from 'lucide-vue-next'
import { useAppStore } from '@/stores/app'
import { confirmAction } from '@/api/request'
const app = useAppStore()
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
          @click="app.minutes = n"
        >
          {{ n }} 分
        </button>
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
</template>
