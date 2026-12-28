import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import * as api from '@/api/ai'

export const useAiStore = defineStore('ai', () => {
  const config = ref(null)
  const wizardVisible = ref(false)
  const pendingAction = ref(null)

  // 状态机：server_disabled / not_configured / disabled / invalid / untested / active
  const state = computed(() => {
    const c = config.value
    if (!c) return 'unknown'
    if (!c.server_enabled) return 'server_disabled'
    if (!c.configured) return 'not_configured'
    if (!c.is_enabled) return 'disabled'
    if (c.verify_status === 'failed') return 'invalid'
    if (c.verify_status === 'untested') return 'untested'
    return 'active'
  })
  const ready = computed(() => state.value === 'active' || state.value === 'untested')
  const chipText = computed(() => {
    const map = {
      unknown: 'AI',
      server_disabled: 'AI 未开启',
      not_configured: 'AI 未接入',
      disabled: 'AI 已停用',
      invalid: 'AI 密钥失效',
      untested: 'AI 待测试',
      active: 'AI 已就绪',
    }
    return map[state.value] || 'AI'
  })

  async function fetchConfig() {
    config.value = await api.getAiConfig()
    return config.value
  }
  async function saveKey(apiKey, provider = 'deepseek', model = '') {
    config.value = await api.saveAiConfig({ api_key: apiKey, provider, model: model || undefined })
    return config.value
  }
  async function testKey() {
    const result = await api.testAiConfig()
    await fetchConfig()
    return result
  }
  async function setEnabled(enabled) {
    config.value = await api.toggleAiConfig(enabled)
    return config.value
  }
  async function removeKey() {
    await api.deleteAiConfig()
    await fetchConfig()
  }

  function openWizard(action) {
    pendingAction.value = typeof action === 'function' ? action : null
    wizardVisible.value = true
  }

  /** 业务入口先调：就绪返回 true；未就绪弹向导并记下待继续动作，完成后自动续做 */
  function ensureReady(action) {
    if (ready.value) return true
    if (state.value === 'server_disabled') return false
    openWizard(action)
    return false
  }

  function resumePending() {
    const action = pendingAction.value
    pendingAction.value = null
    if (action) action()
  }

  function cancelPending() {
    pendingAction.value = null
  }

  return {
    config,
    state,
    ready,
    chipText,
    wizardVisible,
    pendingAction,
    fetchConfig,
    saveKey,
    testKey,
    setEnabled,
    removeKey,
    openWizard,
    ensureReady,
    resumePending,
    cancelPending,
  }
})
