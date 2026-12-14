<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { api, explain } from '../../api'
import MaterialImporter from '../materials/MaterialImporter.vue'
import PracticeRunner from '../practice/PracticeRunner.vue'
import PlanningPage from '../planning/PlanningPage.vue'
import ReviewQueue from '../review/ReviewQueue.vue'

type Course = { courseId: string; title: string; personal: boolean; selected: boolean }
type Section = 'content' | 'planning' | 'review'
defineProps<{ userId: string }>()
const topics: Record<string, string[]> = {
  'sample-course': ['函数与极限', '导数与微分', '不定积分'],
  physics: ['运动学', '力与能量', '电磁学'],
  'data-structures': ['线性表', '树与图', '排序与查找'],
}
const courses = ref<Course[]>([])
const activeCourse = ref<Course | null>(null)
const activeSection = ref<Section>('content')
const pageTitle = ref<HTMLElement>()
const draft = ref('')
const error = ref('')
const busy = ref(false)
const selected = computed(() => courses.value.filter(c => c.selected))
const catalog = computed(() => courses.value.filter(c => !c.selected))
const title = (c: Course) => c.courseId === 'sample-course' ? '高等数学' : c.title

async function openCourse(course: Course | null) {
  activeCourse.value = course
  activeSection.value = 'content'
  await nextTick()
  pageTitle.value?.focus()
}

async function openSection(section: Section) {
  activeSection.value = section
  await nextTick()
  if (section === 'content') pageTitle.value?.focus()
  else document.getElementById(section + '-title')?.focus()
}

async function update(action?: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await action?.()
    courses.value = await api<Course[]>('/courses')
  } catch (e) { error.value = explain(e) }
  finally { busy.value = false }
}
onMounted(() => update())

function create() {
  if (!draft.value.trim()) { error.value = '请输入课程名称。'; return }
  update(async () => {
    const course = await api<Course>('/courses', 'POST', { title: draft.value.trim() })
    draft.value = ''
    await openCourse(course)
  })
}
function rename(c: Course) {
  const name = window.prompt('新的课程名称（最多 60 字）', c.title)
  if (name === null || name.trim() === c.title) return
  if (!name.trim() || name.trim().length > 60) { error.value = '请输入 1 至 60 字的课程名称。'; return }
  update(async () => { await api('/courses/' + c.courseId, 'PATCH', { title: name.trim() }) })
}
function select(c: Course) {
  if (c.selected && !window.confirm('确定移除「' + title(c) + '」？学习记录将保留。')) return
  update(async () => {
    await api('/courses/' + c.courseId + '/selection?selected=' + !c.selected, 'PUT')
    if (!c.selected) await openCourse(c)
  })
}
function remove(c: Course) {
  if (window.confirm('确定删除「' + c.title + '」？课程与资料将无法访问，历史记录保留。'))
    update(async () => { await api('/courses/' + c.courseId, 'DELETE') })
}
</script>

<template>
  <main id="main-content" class="course-hub page-width" tabindex="-1">
    <p v-if="error" role="alert" class="error-text">{{ error }} <button class="text-action" @click="update()">重新加载</button></p>
    <template v-if="activeCourse">
      <button class="text-action back-link" type="button" @click="openCourse(null)">← 返回我的课程</button>
      <header class="page-heading">
        <p class="course-type">{{ !activeCourse.personal ? '预置课程 · 只读内容' : '个人课程' }}</p>
        <h1 ref="pageTitle" tabindex="-1">{{ title(activeCourse) }}</h1>
      </header>

      <nav class="workspace-nav" aria-label="课程工作区">
        <button
          type="button"
          class="workspace-tab"
          :class="{ 'workspace-tab--current': activeSection === 'content' }"
          :aria-current="activeSection === 'content' ? 'page' : undefined"
          @click="openSection('content')"
        >
          {{ !activeCourse.personal ? '课程内容' : '课程资料' }}
        </button>
        <button
          type="button"
          class="workspace-tab"
          :class="{ 'workspace-tab--current': activeSection === 'planning' }"
          :aria-current="activeSection === 'planning' ? 'page' : undefined"
          @click="openSection('planning')"
        >
          学习计划
        </button>
        <button
          type="button"
          class="workspace-tab"
          :class="{ 'workspace-tab--current': activeSection === 'review' }"
          :aria-current="activeSection === 'review' ? 'page' : undefined"
          @click="openSection('review')"
        >
          错题复习
        </button>
      </nav>

      <KeepAlive>
        <PlanningPage v-if="activeSection === 'planning'" :key="activeCourse.courseId" :course-id="activeCourse.courseId" />
      </KeepAlive>

      <ReviewQueue v-if="activeSection === 'review'" :course-id="activeCourse.courseId" />

      <section v-if="activeSection === 'content'" class="workspace" aria-labelledby="workspace-title">
        <template v-if="!activeCourse.personal">
          <h2 id="workspace-title">课程内容</h2>
          <ul class="topic-list">
            <li v-for="topic in topics[activeCourse.courseId]" :key="topic">{{ topic }}</li>
          </ul>
        </template>
        <template v-else>
          <h2 id="workspace-title">课程资料</h2>
          <MaterialImporter :key="activeCourse.courseId" :course-id="activeCourse.courseId" />
        </template>
      </section>

      <section v-if="activeSection === 'content'" class="practice" aria-labelledby="practice-title">
        <h2 id="practice-title">练习</h2>
        <PracticeRunner :key="activeCourse.courseId" :course-id="activeCourse.courseId" :user-id="userId"
          @review="openSection('review')" @back="openCourse(null)" />
      </section>
    </template>


    <template v-else>
      <header class="page-heading page-heading--catalog">
        <h1 ref="pageTitle" tabindex="-1">我的课程</h1>
        <span class="course-count" role="status">{{ busy ? '正在同步…' : '已选 ' + selected.length + ' 门' }}</span>
      </header>
      <div class="course-layout">
        <div>
          <section v-for="(list, i) in [selected, catalog]" :key="i">
            <h2>{{ i ? '可选课程' : '继续学习' }}</h2>
            <p v-if="!list.length && !busy" class="workspace-empty">{{ i ? '已加入全部预置课程。' : '选择一门预置课程，或创建自己的课程。' }}</p>
            <ul class="catalog">
              <li v-for="c in list" :key="c.courseId" class="course-row">
                <div>
                  <p class="course-type">{{ c.personal ? '个人课程' : '预置课程' }}</p>
                  <h3>{{ title(c) }}</h3>
                  <p class="course-description">{{ topics[c.courseId]?.join(' · ') }}</p>
                </div>
                <div class="actions">
                  <button v-if="c.selected" class="button-primary" :disabled="busy" @click="openCourse(c)">进入课程</button>
                  <button v-if="!c.personal" :class="c.selected ? 'text-action' : 'button-secondary'" :disabled="busy" @click="select(c)">{{ c.selected ? '移除' : '加入课程' }}</button>
                  <template v-else>
                    <button class="text-action" :disabled="busy" @click="rename(c)">重命名</button>
                    <button class="text-action" :disabled="busy" @click="remove(c)">删除</button>
                  </template>
                </div>
              </li>
            </ul>
          </section>
        </div>
        <section class="course-create">
          <h2>新建个人课程</h2>
          <p class="course-description">上传自己的课件，按页整理学习资料。</p>
          <form class="course-form" @submit.prevent="create">
            <label for="course-name">课程名称</label>
            <input id="course-name" v-model="draft" maxlength="60" required placeholder="例如，线性代数" />
            <button class="button-primary" :disabled="busy">创建并进入</button>
          </form>
        </section>
      </div>
    </template>
  </main>
</template>

<style scoped>
.actions { display: flex; flex-wrap: wrap; gap: 0.8rem; align-items: center; }
section + section { margin-top: 2rem; }
@media (max-width: 36rem) { .catalog .course-row { grid-template-columns: 1fr; } }
.course-hub {
  padding-block: clamp(2rem, 6vw, 4.75rem);
}

.page-heading {
  padding-block-end: 1.35rem;
  border-block-end: 2px solid var(--color-accent);
}

.page-heading--catalog {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: baseline;
  gap: 0.5rem 1rem;
}

h1,
h2,
h3,
p {
  margin: 0;
}

h1 {
  width: fit-content;
  max-width: 100%;
  font-family: var(--font-heading);
  font-size: clamp(2.15rem, 5vw, 3.65rem);
  line-height: 1.15;
  overflow-wrap: anywhere;
}

h2 {
  font-size: 1rem;
  line-height: 1.5;
}

h3 {
  font-family: var(--font-heading);
  font-size: clamp(1.3rem, 2.6vw, 1.8rem);
  line-height: 1.35;
  overflow-wrap: anywhere;
}

.course-count,
.course-type {
  color: var(--color-muted);
  font-size: 0.9rem;
}

.course-type {
  margin-block-end: 0.35rem;
}

.course-layout {
  display: grid;
  grid-template-columns: minmax(0, 2.2fr) minmax(15rem, 1fr);
  gap: clamp(1.5rem, 4vw, 3.75rem);
  margin-block-start: 2rem;
}

.catalog,
.topic-list {
  margin: 0.8rem 0 0;
  padding: 0;
  border-block-start: 1px solid var(--color-rule);
  list-style: none;
}

.course-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 1rem;
  padding-block: 1.2rem;
  border-block-end: 1px solid var(--color-rule);
}

.course-description {
  margin-block-start: 0.35rem;
  color: var(--color-muted);
  font-size: 0.935rem;
}

.course-action {
  white-space: nowrap;
}

.course-create {
  padding-inline-start: clamp(1.5rem, 3vw, 2.5rem);
  border-inline-start: 1px solid var(--color-rule);
}

.course-form {
  display: grid;
  gap: 0.5rem;
  margin-block-start: 1.2rem;
}

.course-form label {
  font-size: 0.9rem;
  font-weight: 650;
}

.course-form input {
  width: 100%;
  min-height: 2.75rem;
  padding: 0.6rem 0.75rem;
  border: 1px solid var(--color-field);
  border-radius: var(--control-radius);
  background: var(--color-surface);
  color: var(--color-ink);
  font: inherit;
}

.course-form input[aria-invalid='true'] {
  border-color: var(--color-danger);
}

.course-form .button-primary {
  justify-self: start;
  margin-block-start: 0.3rem;
}

.error-text {
  color: var(--color-danger);
  font-size: 0.9rem;
}

.back-link {
  margin-block-end: 1.2rem;
}

.workspace-nav {
  display: flex;
  flex-wrap: wrap;
  gap: 0.25rem;
  margin-block-start: 1.1rem;
  border-block-end: 1px solid var(--color-rule);
}

.workspace-tab {
  min-block-size: 2.25rem;
  padding: 0.45rem 0.85rem;
  border: 0;
  border-block-end: 2px solid transparent;
  border-radius: 0;
  color: var(--color-muted);
  font-weight: 600;
}

.workspace-tab:hover {
  color: var(--color-accent);
}

.workspace-tab--current {
  border-block-end-color: var(--color-accent);
  color: var(--color-accent);
}

.workspace,
.practice {
  max-inline-size: 46rem;
  margin-block-start: 2rem;
}

.topic-list li {
  padding-block: 0.85rem;
  border-block-end: 1px solid var(--color-rule);
}

.workspace-empty {
  margin-block-start: 0.75rem;
  color: var(--color-muted);
}

@media (max-width: 45rem) {
  .course-layout {
    grid-template-columns: minmax(0, 1fr);
  }

  .course-create {
    padding-block-start: 1.25rem;
    padding-inline-start: 0;
    border-block-start: 1px solid var(--color-rule);
    border-inline-start: 0;
  }
}

@media (max-width: 28rem) {
  .course-row {
    gap: 0.65rem;
  }

  .course-action {
    padding-inline: 0.65rem;
  }
}
</style>
