<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'

const props = defineProps<{ courseId: string }>()
type Review = {
  taskId: string
  knowledgePoint: string
  originalDue: string
  due: string
  status: 'open' | 'ignored' | 'completed'
}
const reviews = ref<Review[]>([])
const busy = ref(false)
const error = ref('')

async function load() {
  const courseId = props.courseId
  busy.value = true
  error.value = ''
  try {
    const response = await fetch('/api/reviews?' + new URLSearchParams({ courseId }))
    if (!response.ok) throw new Error(response.status === 401 ? '请先登录。' : '无法加载复习任务。')
    const data: Review[] = await response.json()
    if (props.courseId === courseId) reviews.value = data
  } catch (cause) {
    if (props.courseId === courseId) error.value = cause instanceof Error ? cause.message : '请求失败。'
  } finally {
    if (props.courseId === courseId) busy.value = false
  }
}

async function act(taskId: string, action: 'postpone' | 'ignore' | 'complete') {
  busy.value = true
  error.value = ''
  try {
    const response = await fetch('/api/reviews/' + encodeURIComponent(taskId) + '/actions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action }),
    })
    if (!response.ok) throw new Error('复习操作保存失败，请重试。')
    await load()
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '请求失败。'
    busy.value = false
  }
}

onMounted(load)
watch(() => props.courseId, () => {
  reviews.value = []
  void load()
})
</script>

<template>
  <section aria-label="错题复习" :aria-busy="busy">
    <h2 id="review-title" tabindex="-1">错题复习</h2>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-else-if="!busy && !reviews.length">暂无复习任务。</p>
    <button v-if="error" class="text-action" :disabled="busy" @click="load">重新加载</button>
    <ul>
      <li v-for="review in reviews" :key="review.taskId">
        <strong>{{ review.knowledgePoint === 'sample-topic' ? '导数与微分' : review.knowledgePoint }}</strong>
        <p>复习日期 {{ review.due }}，原定 {{ review.originalDue }}</p>
        <template v-if="review.status === 'open'">
          <button class="text-action" :disabled="busy" @click="act(review.taskId, 'complete')">标记已回顾</button>
          <button class="text-action" :disabled="busy" @click="act(review.taskId, 'postpone')">推迟到明天</button>
          <button class="text-action" :disabled="busy" @click="act(review.taskId, 'ignore')">忽略</button>
        </template>
        <p v-else>{{ review.status === 'completed' ? '已完成' : '已忽略' }}</p>
      </li>
    </ul>
  </section>
</template>
