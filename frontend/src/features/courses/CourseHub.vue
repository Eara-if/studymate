<script setup lang="ts">
import { nextTick, ref } from 'vue'
import { courseNameLimit, presetCourse, readCoursePreview, saveCoursePreview } from './samples'

type OpenCourse = { kind: 'preset' | 'personal'; name: string }

const preview = ref(readCoursePreview())
const activeCourse = ref<OpenCourse | null>(null)
const draft = ref('')
const error = ref('')
const pageTitle = ref<HTMLElement | null>(null)
const courseNameInput = ref<HTMLInputElement | null>(null)

async function openCourse(course: OpenCourse | null) {
  activeCourse.value = course
  await nextTick()
  pageTitle.value?.focus()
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
    error.value = '已有同名的个人课程，可以从下方课程列表进入。'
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
  <main id="main-content" class="course-hub" tabindex="-1">
    <template v-if="activeCourse">
      <button class="back-link" type="button" @click="openCourse(null)">← 返回我的课程</button>
      <header class="page-intro workspace-heading">
        <p class="course-kind">{{ activeCourse.kind === 'preset' ? '预置课程 · 只读内容' : '个人课程' }}</p>
        <h1 ref="pageTitle" tabindex="-1">{{ activeCourse.name }}</h1>
      </header>

      <section class="panel workspace" aria-labelledby="workspace-title">
        <template v-if="activeCourse.kind === 'preset'">
          <h2 id="workspace-title">课程内容</h2>
          <ul class="topic-list">
            <li v-for="topic in presetCourse.topics" :key="topic">{{ topic }}</li>
          </ul>
        </template>
        <template v-else>
          <h2 id="workspace-title">课程资料</h2>
          <p>这门课程还没有资料。</p>
        </template>
      </section>
    </template>

    <template v-else>
      <header class="page-intro">
        <h1 ref="pageTitle" tabindex="-1">我的课程</h1>
        <p>选用预置课程，或创建自己的课程。</p>
      </header>

      <div class="course-options">
        <section class="panel preset-panel" aria-labelledby="preset-title">
          <h2 id="preset-title">预置课程</h2>
          <p class="preset-name">{{ presetCourse.name }}</p>
          <p class="preset-topics">{{ presetCourse.topics.join(' · ') }}</p>
          <button class="primary-button" type="button" @click="selectPresetCourse">
            {{ preview.selectedPreset ? "进入" + presetCourse.name : "选用并进入" + presetCourse.name }}
          </button>
        </section>

        <section class="panel" aria-labelledby="create-title">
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
            <button class="primary-button" type="submit">创建课程</button>
          </form>
        </section>
      </div>

      <section class="panel saved-panel" aria-labelledby="saved-title">
        <h2 id="saved-title">课程列表</h2>
        <ul v-if="preview.selectedPreset || preview.personalCourses.length" class="saved-list">
          <li v-if="preview.selectedPreset">
            <span class="saved-name"><strong>{{ presetCourse.name }}</strong><small>预置课程</small></span>
            <button class="secondary-button" type="button" @click="selectPresetCourse">
              进入{{ presetCourse.name }}
            </button>
          </li>
          <li v-for="name in preview.personalCourses" :key="name">
            <span class="saved-name"><strong>{{ name }}</strong><small>个人课程</small></span>
            <button class="secondary-button" type="button" @click="openCourse({ kind: 'personal', name })">
              进入{{ name }}
            </button>
          </li>
        </ul>
        <p v-else class="empty-list">选用或创建的课程会显示在这里。</p>
      </section>
    </template>
  </main>
</template>

<style scoped>
.course-hub {
  width: min(68rem, calc(100% - 3rem));
  margin-inline: auto;
  padding-block: clamp(2rem, 6vw, 4.5rem);
}

.page-intro {
  margin-bottom: 2rem;
}

h1,
h2,
p {
  margin: 0;
}

h1 {
  width: fit-content;
  max-width: 100%;
  color: #132d45;
  font-size: clamp(2rem, 4.5vw, 3.25rem);
  line-height: 1.15;
  letter-spacing: -0.04em;
  overflow-wrap: anywhere;
}

h2 {
  font-size: 1.2rem;
  line-height: 1.4;
}

.page-intro p,
.workspace p {
  margin-top: 0.7rem;
  color: #496073;
}

.course-options {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1.25rem;
}

.panel {
  min-width: 0;
  padding: clamp(1.25rem, 3vw, 2rem);
  border: 1px solid #d9e2e9;
  border-radius: 1rem;
  background: #fff;
}

.preset-panel {
  border-color: #c7dde4;
  background: #eaf5f7;
}

.preset-panel h2 {
  color: #235268;
}

.preset-name {
  margin-top: 1rem;
  font-size: 1.75rem;
  font-weight: 750;
}

.preset-topics {
  margin: 0.3rem 0 1.4rem;
  color: #3c5c6b;
}

.course-form {
  display: grid;
  gap: 0.5rem;
  margin-top: 1rem;
}

.course-form label {
  font-weight: 650;
}

.course-form input {
  width: 100%;
  padding: 0.65rem 0.8rem;
  border: 1px solid #9aabb7;
  border-radius: 0.55rem;
  color: #132d45;
  font: inherit;
}

.course-form input[aria-invalid='true'] {
  border-color: #a72634;
}

.error-text {
  color: #a72634;
  font-size: 0.9rem;
}

.primary-button {
  justify-self: start;
  margin-top: 0.5rem;
  background: #136158;
  color: #fff;
}

.primary-button:hover {
  background: #104c46;
}

.saved-panel {
  margin-top: 1.25rem;
}

.saved-list,
.topic-list {
  margin: 0;
  padding: 0;
  list-style: none;
}

.saved-list li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  padding-block: 0.85rem;
}

.saved-list li + li,
.topic-list li + li {
  border-top: 1px solid #d9e2e9;
}

.saved-name,
.secondary-button {
  min-width: 0;
  overflow-wrap: anywhere;
}

.saved-name small {
  display: block;
  margin-top: 0.15rem;
  color: #496073;
}

.secondary-button,
.back-link {
  border-color: #bfd4d7;
  background: #f4faf9;
  color: #145f58;
}

.secondary-button:hover,
.back-link:hover {
  background: #e1f1ee;
}

.back-link {
  margin-bottom: 1.5rem;
}

.workspace-heading .course-kind {
  margin: 0 0 0.55rem;
  color: #26645e;
  font-weight: 650;
}

.topic-list li {
  padding-block: 0.9rem;
}

.empty-list {
  margin-top: 0.75rem;
  color: #496073;
}

@media (max-width: 43rem) {
  .course-hub {
    width: calc(100% - 2rem);
  }

  .course-options {
    grid-template-columns: 1fr;
  }
}
</style>
