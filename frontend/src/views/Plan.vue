<script setup>
import { ref, watch } from 'vue'
import { History } from 'lucide-vue-next'
import TaskList from '@/components/TaskList.vue'
import Focus from '@/components/Focus.vue'
import { api } from '@/api/request'
import { useAppStore } from '@/stores/app'
const app = useAppStore()
const history = ref([])
const date = ref('')
const status = ref('finished')
watch(
  [date, status, () => app.stats],
  async (_, __, cleanup) => {
    let current = true
    cleanup(() => {
      current = false
    })
    const data = await api.get('/focus-sessions/history', {
      date: date.value || undefined,
      status: status.value,
    })
    if (current) history.value = data
  },
  { immediate: true },
)
</script>
<template>
  <div class="wrap page stack">
    <h1>今日计划</h1>
    <div class="columns"><TaskList /><Focus /></div>
    <section class="glass">
      <div class="spread">
        <h2><History />专注记录</h2>
        <div class="filters">
          <input type="date" v-model="date" aria-label="记录日期" /><select
            v-model="status"
            aria-label="专注状态"
          >
            <option value="finished">已结束</option>
            <option value="abandoned">已放弃</option>
          </select>
        </div>
      </div>
      <div class="row" v-for="s in history" :key="s.id">
        <div class="item-text">
          {{ s.task_title || '自由专注' }}<small>{{ s.start_time }} 至 {{ s.end_time }}</small>
        </div>
        {{ s.duration_min }} 分钟
      </div>
      <div v-if="!history.length" class="empty">暂无专注记录</div>
    </section>
  </div>
</template>
