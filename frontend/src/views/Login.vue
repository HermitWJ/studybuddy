<script setup>
import { ref, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowRight, Eye, EyeOff, LockKeyhole, UserRound } from 'lucide-vue-next'
import Brand from '@/components/Brand.vue'
import { api } from '@/api/request'
const route = useRoute()
const router = useRouter()
const creating = computed(() => route.path === '/register')
const username = ref(localStorage.getItem('sp_name') || '')
const remember = ref(!!username.value)
const password = ref('')
const repeat = ref('')
const shown = ref(false)
const error = ref('')
const busy = ref(false)

async function submit() {
  if (busy.value) return
  if (creating.value && password.value !== repeat.value) {
    error.value = '两次输入的密码不一致'
    return
  }
  busy.value = true
  try {
    const result = await api.post('/auth' + route.path, {
      username: username.value,
      password: password.value,
    })
    localStorage.setItem('sp_token', result.token)
    localStorage.setItem('sp_refresh', result.refresh)
    localStorage.setItem('sp_name', remember.value ? username.value : '')
    const back = route.query.redirect
    const home = result.user?.role === 'admin' ? '/manage' : '/'
    const deepLink = typeof back === 'string' && back !== '/' && /^\/(?!\/)/.test(back)
    await router.replace(deepLink && home !== '/manage' ? back : home)
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <main class="auth">
    <Brand />
    <form class="glass auth-form" @submit.prevent="submit" @input="error = ''">
      <h1>{{ creating ? '创建账号' : '欢迎回来' }}</h1>
      <p>{{ creating ? '注册学程，开启你的第一个学习阶段' : '登录学程，继续你的学习计划' }}</p>
      <label
        >用户名
        <span class="input-icon"
          ><UserRound /><input
            v-model.trim="username"
            required
            autocomplete="username"
            :minlength="creating ? 3 : 1"
            maxlength="64"
            :placeholder="creating ? '3 至 64 个字符' : '请输入用户名'"
        /></span>
      </label>
      <label
        >密码
        <span class="input-icon"
          ><LockKeyhole /><input
            v-model="password"
            :type="shown ? 'text' : 'password'"
            required
            :autocomplete="creating ? 'new-password' : 'current-password'"
            :minlength="creating ? 6 : 1"
            maxlength="128"
            :placeholder="creating ? '至少 6 个字符' : '请输入密码'"
          />
          <button
            type="button"
            class="icon"
            :aria-label="shown ? '隐藏密码' : '显示密码'"
            @click="shown = !shown"
          >
            <EyeOff v-if="shown" /><Eye v-else />
          </button>
        </span>
      </label>
      <label v-if="creating"
        >确认密码<input
          v-model="repeat"
          autocomplete="new-password"
          required
          type="password"
          placeholder="请再次输入密码"
      /></label>
      <label v-else class="inline"><input v-model="remember" type="checkbox" />记住用户名</label>
      <div v-if="error" role="alert" class="danger">{{ error }}</div>
      <button class="primary" :disabled="busy">
        {{ busy ? '请稍候…' : creating ? '注册并登录' : '登录' }}<ArrowRight />
      </button>
      <div class="auth-link">
        {{ creating ? '已有账号？' : '还没有账号？' }}
        <RouterLink :to="{ path: creating ? '/login' : '/register', query: route.query }">{{
          creating ? '返回登录' : '立即注册'
        }}</RouterLink>
      </div>
    </form>
  </main>
</template>
