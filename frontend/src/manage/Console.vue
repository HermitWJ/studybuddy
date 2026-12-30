<script setup>
import { onMounted, ref } from 'vue'
import { api, signOut } from '@/api/request'
import { isAdmin } from './model'
import Workspace from './Workspace.vue'
const user = ref(null)
const phase = ref('loading')
async function check() {
  phase.value = 'loading'
  try {
    const data = await api.get('/users/me')
    if (!isAdmin(data.user)) {
      phase.value = 'denied'
      return
    }
    user.value = data.user
    phase.value = 'ready'
  } catch {
    phase.value = 'failed'
  }
}
onMounted(check)
</script>

<template>
  <Workspace v-if="phase === 'ready'" :user="user" />
  <main v-else class="empty" style="min-height: 90vh" role="status">
    <span v-if="phase === 'loading'">正在验证管理员身份…</span>
    <template v-else>
      <h2>{{ phase === 'denied' ? '当前账号没有管理权限' : '暂时无法验证身份' }}</h2>
      <button v-if="phase === 'failed'" class="primary" @click="check">重试</button>
      <RouterLink v-if="phase === 'denied'" class="link" to="/">返回学习端</RouterLink>
      <button class="link" @click="signOut()">切换账号</button>
    </template>
  </main>
</template>
