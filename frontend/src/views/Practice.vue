<script setup>
import { ref } from 'vue'
import Vocabulary from '@/components/Vocabulary.vue'
import Exams from '@/components/Exams.vue'
const tab = ref('词海拾贝')
const locked = ref(false)
</script>
<template>
  <div class="wrap page stack">
    <div class="spread">
      <h1>学测评估</h1>
      <div class="tabs">
        <button
          v-for="t in ['词海拾贝', '生词本', '题库', '练习卷', '错题本']"
          :key="t"
          :disabled="locked"
          :class="{ active: t === tab }"
          @click="tab = t"
        >
          {{ t }}
        </button>
      </div>
    </div>
    <Vocabulary v-if="['词海拾贝', '生词本'].includes(tab)" :key="tab" :wrong="tab === '生词本'" />
    <Exams v-else :tab="tab" @lock="locked = $event" @tab="tab = $event" />
  </div>
</template>
