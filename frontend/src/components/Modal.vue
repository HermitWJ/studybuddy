<script setup>
import { onMounted, ref, onUnmounted } from 'vue'
import { X } from 'lucide-vue-next'
const props = defineProps({ title: String, save: Function, submit: { default: '保存' }, wide: Boolean })
const emit = defineEmits(['close'])
const dialog = ref()
const busy = ref(false)
const error = ref('')
onMounted(() => dialog.value.showModal())
onUnmounted(() => dialog.value?.close())
async function send() {
  if (busy.value || !props.save) return
  busy.value = true
  error.value = ''
  try {
    if ((await props.save()) !== false) emit('close')
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <dialog ref="dialog" :aria-label="title" :class="{ wide }" @cancel.prevent="!busy && emit('close')">
    <form class="stack" :data-saving="busy || undefined" @submit.prevent="send">
      <div class="spread">
        <h2>{{ title }}</h2>
        <button aria-label="关闭" type="button" class="icon" :disabled="busy" @click="emit('close')">
          <X />
        </button>
      </div>
      <slot />
      <div v-if="error" class="danger" role="alert">{{ error }}</div>
      <button v-if="save" class="primary" :disabled="busy">{{ busy ? '提交中…' : submit }}</button>
    </form>
  </dialog>
</template>
