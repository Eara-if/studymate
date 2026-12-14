<script setup lang="ts">
import { nextTick, ref } from 'vue'
import { courseNameLimit, presetCourse, readCoursePreview, saveCoursePreview } from './samples'
import MaterialImporter from '../materials/MaterialImporter.vue'
import PracticeRunner from '../practice/PracticeRunner.vue'
import PlanningPage from '../planning/PlanningPage.vue'
import ReviewQueue from '../review/ReviewQueue.vue'

type OpenCourse = { kind: 'preset' | 'personal'; name: string }
type CourseSection = 'content' | 'planning' | 'review'

const preview = ref(readCoursePreview())
const activeCourse = ref<OpenCourse | null>(null)
const activeSection = ref<CourseSection>('content')
const draft = ref('')
const error = ref('')
const pageTitle = ref<HTMLElement | null>(null)
const courseNameInput = ref<HTMLInputElement | null>(null)

async function openCourse(course: OpenCourse | null) {
  activeCourse.value = course
  activeSection.value = 'content'
  await nextTick()
  pageTitle.value?.focus()
}

async function openSection(section: CourseSection) {
  activeSection.value = section
  await nextTick()
  const focusTarget =
    section === 'content'
      ? pageTitle.value
      : document.getElementById(section === 'planning' ? 'planning-title' : 'review-title')
  focusTarget?.focus()
}

function selectPresetCourse() {
  if (!preview.value.selectedPreset) {
    preview.value.selectedPreset = true
    saveCoursePreview(preview.value)
  }
  return openCourse({ kind: 'preset', name: presetCourse.name })
}

function createPersonalCourse() {
  error.value = ''
  const name = draft.value.trim()
  if (!name) {
    error.value = '请输入课程名称。'
  } else if (name.length > courseNameLimit) {
    error.value = `课程名称最多 ${courseNameLimit} 个字符。`
  } else if (preview.value.personalCourses.some((course) => course.toLowerCase() === name.toLowerCase())) {
    error.value = '已有同名的个人课程，可以从课程目录进入。'
  }

  if (error.value) {
    courseNameInput.value?.focus()
    return
  }

  preview.value.personalCourses.push(name)
  saveCoursePreview(preview.value)
  draft.value = ''
  return openCourse({ kind: 'personal', name })
}
</script>

<template>
  <main id="main-content" class="course-hub page-width" tabindex="-1">
    <template v-if="activeCourse">
      <button class="text-action back-link" type="button" @click="openCourse(null)">← 返回我的课程</button>
      <header class="page-heading">
        <p class="course-type">{{ activeCourse.kind === 'preset' ? '预置课程 · 只读内容' : '个人课程' }}</p>
        <h1 ref="pageTitle" tabindex="-1">{{ activeCourse.name }}</h1>
      </header>

      <nav class="workspace-nav" aria-label="课程工作区">
        <button
          type="button"
          class="workspace-tab"
          :class="{ 'workspace-tab--current': activeSection === 'content' }"
          :aria-current="activeSection === 'content' ? 'page' : undefined"
          @click="openSection('content')"
        >
          {{ activeCourse.kind === 'preset' ? '课程内容' : '课程资料' }}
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

      <PlanningPage v-if="activeSection === 'planning'" :course-id="activeCourse.name" />

      <ReviewQueue v-else-if="activeSection === 'review'" :course-id="activeCourse.name" />

      <section v-else class="workspace" aria-labelledby="workspace-title">
        <template v-if="activeCourse.kind === 'preset'">
          <h2 id="workspace-title">课程内容</h2>
          <ul class="topic-list">
            <li v-for="topic in presetCourse.topics" :key="topic">{{ topic }}</li>
          </ul>
        </template>
        <template v-else>
          <h2 id="workspace-title">课程资料</h2>
          <MaterialImporter />
        </template>
      </section>

      <section v-if="activeSection === 'content'" class="practice" aria-labelledby="practice-title">
        <h2 id="practice-title">练习</h2>
        <PracticeRunner />
      </section>
    </template>

    <template v-else>
      <header class="page-heading page-heading--catalog">
        <h1 ref="pageTitle" tabindex="-1">我的课程</h1>
        <p class="course-count">已选 {{ preview.personalCourses.length + Number(preview.selectedPreset) }} 门</p>
      </header>

      <div class="course-layout">
        <section aria-labelledby="catalog-title">
          <h2 id="catalog-title">课程目录</h2>
          <ul class="catalog">
            <li class="course-row">
              <div>
                <p class="course-type">预置课程</p>
                <h3>{{ presetCourse.name }}</h3>
                <p class="course-description">{{ presetCourse.topics.join(' · ') }}</p>
              </div>
              <button
                class="button-secondary course-action"
                type="button"
                :aria-label="(preview.selectedPreset ? '进入' : '选用并进入') + presetCourse.name"
                @click="selectPresetCourse"
              >
                {{ preview.selectedPreset ? '进入' : '选用并进入' }}
              </button>
            </li>
            <li v-for="name in preview.personalCourses" :key="name" class="course-row">
              <div>
                <p class="course-type">个人课程</p>
                <h3>{{ name }}</h3>
              </div>
              <button
                class="button-secondary course-action"
                type="button"
                :aria-label="'进入' + name"
                @click="openCourse({ kind: 'personal', name })"
              >
                进入
              </button>
            </li>
          </ul>
        </section>

        <section class="course-create" aria-labelledby="create-title">
          <h2 id="create-title">新建个人课程</h2>
          <form class="course-form" novalidate @submit.prevent="createPersonalCourse">
            <label for="course-name">课程名称</label>
            <input
              id="course-name"
              ref="courseNameInput"
              v-model="draft"
              type="text"
              placeholder="例如 数据结构"
              :maxlength="courseNameLimit"
              :aria-invalid="!!error"
              :aria-describedby="error ? 'name-error' : undefined"
              required
              @input="error = ''"
            />
            <p v-if="error" id="name-error" class="error-text" role="alert">{{ error }}</p>
            <button class="button-primary" type="submit">创建课程</button>
          </form>
        </section>
      </div>
    </template>
  </main>
</template>

<style scoped>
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
