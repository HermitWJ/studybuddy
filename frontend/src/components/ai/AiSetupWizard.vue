<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { X } from 'lucide-vue-next'
import { useAiStore } from '@/stores/ai'

const ai = useAiStore()
const dialogEl = ref()
const step = ref(0)
const agreed = ref(false)
const providerId = ref('deepseek')
const modelId = ref('deepseek-chat')
const apiKey = ref('')
const showKey = ref(false)
const busy = ref(false)
const manageBusy = ref(false)
const keyError = ref('')
const tip = ref('')
const testResult = ref(null)
const confirmDelete = ref(false)

const config = computed(() => ai.config)
const providers = computed(() => config.value?.providers || [])
const freeGuide = computed(() => config.value?.free_guide || [])
const currentProvider = computed(
  () => providers.value.find((p) => p.id === providerId.value) || null,
)
const steps = ['说明与同意', '选供应商与免费渠道', '填 Key 测试', '完成']

onMounted(() => {
  if (ai.wizardVisible) initDialog()
})
onUnmounted(() => {
  if (dialogEl.value?.open) dialogEl.value.close()
})
watch(
  () => ai.wizardVisible,
  (visible) => {
    if (!dialogEl.value) return
    if (visible) initDialog()
    else if (dialogEl.value.open) dialogEl.value.close()
  },
)

function initDialog() {
  step.value = 0
  agreed.value = false
  keyError.value = ''
  tip.value = ''
  testResult.value = null
  confirmDelete.value = false
  apiKey.value = ''
  const cur =
    providers.value.find((p) => p.id === config.value?.provider) ||
    providers.value.find((p) => p.id === 'deepseek') ||
    providers.value[0]
  if (cur) {
    providerId.value = cur.id
    modelId.value =
      config.value?.provider === cur.id && cur.models.includes(config.value?.model)
        ? config.value.model
        : cur.default_model
  }
  if (!dialogEl.value.open) dialogEl.value.showModal()
}

function pickProvider(p) {
  providerId.value = p.id
  modelId.value = p.default_model || p.models[0]
}

function pickGuide(g) {
  const target = providers.value.find((p) => p.id === g.provider)
  if (target) pickProvider(target)
  step.value = 2
  keyError.value = ''
}

function closeWizard() {
  ai.wizardVisible = false
  ai.cancelPending()
  apiKey.value = ''
}

async function onSubmit() {
  if (busy.value || !apiKey.value) return
  keyError.value = ''
  testResult.value = null
  busy.value = true
  try {
    await ai.saveKey(apiKey.value, providerId.value, modelId.value)
    testResult.value = await ai.testKey()
    apiKey.value = ''
    if (testResult.value.ok) step.value = 3
  } catch (e) {
    const fieldErrs = e?.data?.field_errors
    const firstField = fieldErrs && Object.values(fieldErrs).flat()[0]
    keyError.value = firstField || e?.message || '保存或测试失败，请重试'
  } finally {
    busy.value = false
  }
}

function onFinish() {
  ai.wizardVisible = false
  apiKey.value = ''
  ai.resumePending()
}

async function toggleEnabled() {
  if (manageBusy.value) return
  manageBusy.value = true
  keyError.value = ''
  try {
    await ai.setEnabled(!config.value?.is_enabled)
    tip.value = ai.config?.is_enabled ? '已重新启用' : '已停用 AI 助手'
  } catch (e) {
    keyError.value = e.message
  } finally {
    manageBusy.value = false
  }
}

async function removeKey() {
  if (manageBusy.value) return
  manageBusy.value = true
  keyError.value = ''
  try {
    await ai.removeKey()
    confirmDelete.value = false
    tip.value = '已删除 API Key'
  } catch (e) {
    keyError.value = e.message
  } finally {
    manageBusy.value = false
  }
}
</script>

<template>
  <dialog ref="dialogEl" class="ai-wizard" aria-label="接入 AI 学习助手" @cancel.prevent="closeWizard">
    <div class="wiz stack">
      <div class="spread">
        <div>
          <h2>接入 AI 学习助手</h2>
          <small>使用你自己的模型 API Key（支持 DeepSeek / 千问 / 豆包 / 智谱免费模型），额度归你自己的账号</small>
        </div>
        <button type="button" class="icon" aria-label="关闭" :disabled="busy" @click="closeWizard">
          <X />
        </button>
      </div>

      <div class="tabs wiz-steps">
        <button
          v-for="(label, i) in steps"
          :key="label"
          type="button"
          :class="{ active: step === i }"
          :disabled="i > step || busy"
          @click="i <= step && (step = i)"
        >
          {{ i + 1 }}. {{ label }}
        </button>
      </div>

      <div v-if="config?.configured && step < 3" class="banner wiz-manage">
        <small>
          当前已保存：{{ currentProvider?.label || config.provider }} · {{ config.model }}（{{
            config.key_mask
          }}） · 今日剩余 {{ config.quota?.remaining ?? 0 }} 次
        </small>
        <div class="filters">
          <button type="button" class="soft" :disabled="manageBusy" @click="toggleEnabled">
            {{ config.is_enabled ? '停用 AI' : '启用 AI' }}
          </button>
          <template v-if="confirmDelete">
            <button type="button" class="soft" :disabled="manageBusy" @click="removeKey">确认删除</button>
            <button type="button" class="link" :disabled="manageBusy" @click="confirmDelete = false">取消</button>
          </template>
          <button v-else type="button" class="link" :disabled="manageBusy" @click="confirmDelete = true">
            删除 Key
          </button>
        </div>
        <small v-if="confirmDelete" class="danger">删除后 AI 功能将不可用，历史调用记录保留。</small>
      </div>

      <div v-if="step === 0" class="stack wiz-pane">
        <ul class="wiz-notes">
          <li>AI 助手使用 <b>你自己账号的 API Key</b>，模型调用额度与账单归你所有；平台不提供公共 Key 池。</li>
          <li>讲解和出题会向所选模型发送课件文字、题目或对话内容。知识图谱会使用所选多页文本及补充内容，请勿提交敏感资料。</li>
          <li>Key 通过 Fernet 加密保存在本系统，接口只回显掩码，可随时停用或删除。</li>
          <li><b>想免费用？</b>下一步为你准备了两条正规免费渠道：智谱 GLM Flash 长期免费模型、DeepSeek 官方新户体验赠额。</li>
        </ul>
        <label class="inline">
          <input v-model="agreed" type="checkbox" />我已知晓并同意上述说明
        </label>
      </div>

      <div v-else-if="step === 1" class="stack wiz-pane scroll-pane">
        <p class="wiz-tip">以下供应商与模型均来自服务端白名单（点击卡片选择）：</p>
        <div class="wiz-providers">
          <button
            v-for="p in providers"
            :key="p.id"
            type="button"
            class="wiz-provider"
            :class="{ active: providerId === p.id }"
            @click="pickProvider(p)"
          >
            <b>{{ p.label }}</b>
            <span>默认模型：{{ p.default_model }}</span>
            <small>{{ p.free_tier_note }}</small>
          </button>
        </div>
        <h3>免费额度渠道（需到对应官网免费注册并创建你自己的 API Key）</h3>
        <div class="wiz-guide">
          <div v-for="g in freeGuide" :key="g.title" class="glass stack wiz-guide-card">
            <b>{{ g.title }}</b>
            <small>{{ g.description }}</small>
            <div class="filters">
              <a :href="g.url" target="_blank" rel="noopener" class="link">打开官网领 Key ↗</a>
              <button type="button" class="soft" @click="pickGuide(g)">我已领到，去填 Key</button>
            </div>
          </div>
        </div>
      </div>

      <div v-else-if="step === 2" class="stack wiz-pane">
        <div class="pair">
          <label>供应商<input :model-value="currentProvider?.label" disabled /></label>
          <label>
            模型
            <select v-model="modelId" class="wiz-full">
              <option v-for="m in currentProvider?.models || []" :key="m" :value="m">{{ m }}</option>
            </select>
          </label>
        </div>
        <label>
          API Key
          <div class="filters wiz-key-row">
            <input
              v-model.trim="apiKey"
              :type="showKey ? 'text' : 'password'"
              :placeholder="currentProvider?.key_hint || '粘贴你的 API Key'"
              autocomplete="off"
              spellcheck="false"
              maxlength="256"
            />
            <button type="button" class="link" @click="showKey = !showKey">
              {{ showKey ? '隐藏' : '显示' }}
            </button>
          </div>
        </label>
        <small class="wiz-tip">
          Key 仅加密保存在本系统，用于代你调用 {{ currentProvider?.label }}；可在「{{
            currentProvider?.label
          }}」控制台获取（<a :href="currentProvider?.console_url" target="_blank" rel="noopener">打开控制台 ↗</a>）。
        </small>
        <div v-if="keyError" class="danger" role="alert">{{ keyError }}</div>
        <div v-if="testResult && !testResult.ok" class="banner wiz-err" role="alert">
          <b>测试未通过：{{ testResult.message }}</b>
          <small>已为你保留保存的配置，可修改 Key 后重试（原因：{{ testResult.reason }}）。</small>
        </div>
      </div>

      <div v-else class="stack wiz-pane">
        <div class="banner stack">
          <b>AI 助手已就绪：{{ currentProvider?.label || config?.provider }} · {{ config?.model }}</b>
          <span>已保存密钥：<code>{{ config?.key_mask }}</code></span>
          <span>今日剩余调用：{{ config?.quota?.remaining ?? 0 }} / {{ config?.quota?.daily_limit ?? 0 }} 次</span>
        </div>
        <small class="wiz-tip">AI 生成内容仅供参考，请以教材与老师讲解为准。</small>
      </div>

      <div v-if="tip" class="wiz-tip">{{ tip }}</div>

      <div class="spread wiz-footer">
        <div>
          <button v-if="step > 0 && step < 3" type="button" class="link" :disabled="busy" @click="step -= 1">
            上一步
          </button>
        </div>
        <div class="filters">
          <button type="button" class="soft" :disabled="busy" @click="closeWizard">关闭</button>
          <button
            v-if="step === 0"
            type="button"
            class="primary"
            :disabled="!agreed"
            @click="step = 1"
          >
            下一步
          </button>
          <button
            v-else-if="step === 1"
            type="button"
            class="primary"
            :disabled="!providerId"
            @click="step = 2"
          >
            下一步：填写 Key
          </button>
          <button
            v-else-if="step === 2"
            type="button"
            class="primary"
            :disabled="busy || !apiKey || !modelId"
            @click="onSubmit"
          >
            {{ busy ? '正在连接并测试…' : '测试并保存' }}
          </button>
          <button v-else type="button" class="primary" @click="onFinish">开始使用</button>
        </div>
      </div>
    </div>
  </dialog>
</template>

<style scoped>
dialog.ai-wizard {
  background: linear-gradient(150deg, #fffffffa, #eff7fff2);
  width: min(680px, 94vw);
  max-height: 92dvh;
}
.wiz {
  gap: 16px;
}
.wiz-steps {
  display: flex;
  flex-wrap: wrap;
}
.wiz-steps button {
  font-size: 13px;
  padding: 6px 10px;
}
.wiz-pane {
  gap: 12px;
}
.scroll-pane {
  max-height: 50dvh;
  overflow: auto;
}
.wiz-notes {
  margin: 0;
  padding-left: 20px;
  line-height: 1.8;
  color: var(--ink);
}
.wiz-tip {
  font-size: 13px;
  color: var(--muted);
}
.wiz-providers {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px;
}
.wiz-provider {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  text-align: left;
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: #fff;
  color: var(--ink);
  min-height: 0;
}
.wiz-provider.active {
  border-color: var(--navy);
  box-shadow: 0 0 0 2px rgba(6, 36, 62, 0.12);
}
.wiz-provider small {
  color: var(--muted);
  font-size: 12px;
}
.wiz-guide {
  display: grid;
  grid-template-columns: 1fr;
  gap: 10px;
}
.wiz-guide-card {
  padding: 12px 14px;
  gap: 8px;
}
.wiz-full,
.wiz-key-row input {
  width: 100%;
  max-width: none;
}
.wiz-key-row {
  flex-wrap: nowrap;
  margin-top: 6px;
}
.wiz-err {
  flex-direction: column;
  align-items: flex-start;
}
.danger {
  color: var(--error);
  font-size: 13px;
}
.wiz-manage {
  flex-wrap: wrap;
  gap: 8px;
}
</style>
