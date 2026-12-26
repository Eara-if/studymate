<script setup lang="ts">
import { computed, nextTick, onActivated, ref } from 'vue'
import Icon from '../../Icon.vue'
import SubjectArt from './SubjectArt.vue'
import { api, explain } from '../../api'
import MaterialImporter from '../materials/MaterialImporter.vue'
import AiTutor from '../ai/AiTutor.vue'
import PracticeRunner from '../practice/PracticeRunner.vue'
import PlanningPage from '../planning/PlanningPage.vue'
import WeekRecord from './WeekRecord.vue'
import ReviewQueue from '../review/ReviewQueue.vue'
import { useCompanion, type Destination } from '../companion/state'
const planning = ref<InstanceType<typeof PlanningPage>>()
const companion = useCompanion()
async function jump(to:Destination){
  const course = courses.value.find(c=>c.courseId===to.courseId && c.selected)
  if (!course) { await update(); }
  const target = courses.value.find(c=>c.courseId===to.courseId && c.selected)
  if (!target) { await companion.refresh(); return }
  activeCourse.value=target
  await openSection(to.section)
  if(to.section==='planning') await planning.value?.showProgress()
}
defineExpose({jump})

type Course = { courseId: string; title: string; personal: boolean; selected: boolean }
type Section = 'content' | 'planning' | 'review' | 'week' | 'ai'
defineProps<{ userId: string; practiceCount:number }>()
const mathTopics = ['函数与极限', '导数与微分', '不定积分']
const summaries: Record<string, string> = {
  'sample-course': mathTopics.join(' · '),
  physics: '高校物理试卷改编 · 可按年份和知识点练习',
  'data-structures': '408 试卷改编 · 可按年份和知识点练习',
}
const courses = ref<Course[]>([])
const activeCourse = ref<Course | null>(null)
const reportId = ref('')
const activeSection = ref<Section>('content')
const pageTitle = ref<HTMLElement>()
const modal = ref<HTMLDialogElement>()
const input = ref<HTMLInputElement>()
const editing = ref<Course>()
function showForm(course?: Course) {
  editing.value = course
  draft.value = course?.title ?? ''
  error.value = ''
  modal.value?.showModal()
  input.value?.focus()
}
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

async function openSection(section: Section, report = '') {
  reportId.value = report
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
    if (action) void companion.refresh()
  } catch (e) { error.value = explain(e) }
  finally { busy.value = false }
}
onActivated(() => update())

function create() {
  if (!draft.value.trim()) { error.value = '请输入课程名称。'; return }
  update(async () => {
    const c = editing.value
    const course = await api<Course>(c ? '/courses/' + c.courseId : '/courses', c ? 'PATCH' : 'POST', { title: draft.value.trim() })
    modal.value?.close()
    draft.value = ''
    if (!c) await openCourse(course)
  })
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
    <p v-if="error && !modal?.open" role="alert" class="error-text">{{ error }} <button class="text-action" @click="update()">重新加载</button></p>
    <template v-if="activeCourse">
      <button class="text-action back-link" type="button" @click="openCourse(null)"><Icon name="back" :size="17"/>返回我的课程</button>
      <header class="page-heading" :data-id="activeCourse.courseId"><div>
        <p class="course-type">{{ !activeCourse.personal ? '预置课程 · 只读内容' : '个人课程' }}</p>
        <h1 ref="pageTitle" tabindex="-1">{{ title(activeCourse) }}</h1>
      </div><SubjectArt :id="activeCourse.courseId"/></header>

      <nav class="workspace-nav" aria-label="课程工作区">
        <button
          type="button"
          class="workspace-tab"
          :class="{ 'workspace-tab--current': activeSection === 'content' }"
          :aria-current="activeSection === 'content' ? 'page' : undefined"
          @click="openSection('content')"
        >
          <Icon name="book"/>{{ !activeCourse.personal ? '课程内容' : '课程资料' }}
        </button>
        <button v-if="activeCourse.personal" class="workspace-tab"
          :class="{ 'workspace-tab--current': activeSection === 'ai' }"
          :aria-current="activeSection === 'ai' ? 'page' : undefined" @click="openSection('ai')">
          <Icon name="pencil"/>AI 辅导
        </button>
        <button
          type="button"
          class="workspace-tab"
          :class="{ 'workspace-tab--current': activeSection === 'planning' }"
          :aria-current="activeSection === 'planning' ? 'page' : undefined"
          @click="openSection('planning')"
        >
          <Icon name="plan"/>学习计划
        </button>
        <button
          type="button"
          class="workspace-tab"
          :class="{ 'workspace-tab--current': activeSection === 'review' }"
          :aria-current="activeSection === 'review' ? 'page' : undefined"
          @click="openSection('review')"
        >
          <Icon name="review"/>错题复习
        </button>
        <button class="workspace-tab" :class="{ 'workspace-tab--current': activeSection === 'week' }"
          :aria-current="activeSection === 'week' ? 'page' : undefined" @click="openSection('week')">
          <Icon name="grid"/>本周记录
        </button>
      </nav>

      <AiTutor v-if="activeSection==='ai' && activeCourse.personal" :key="activeCourse.courseId"
        :course-id="activeCourse.courseId" @materials="openSection('content')"/>
      <WeekRecord v-if="activeSection === 'week'" :key="activeCourse.courseId" :course-id="activeCourse.courseId"
        @report="id => openSection('planning', id)" @planning="openSection('planning')" @review="openSection('review')"/>
      <KeepAlive>
        <PlanningPage ref="planning" :course-title="activeCourse.title" :report-id="reportId" v-if="activeSection === 'planning'" :key="activeCourse.courseId + reportId" :course-id="activeCourse.courseId" />
      </KeepAlive>

      <ReviewQueue class="surface" v-if="activeSection === 'review'" :course-id="activeCourse.courseId" />

      <section v-if="activeSection === 'content' && (activeCourse.personal || activeCourse.courseId === 'sample-course')" class="workspace surface" aria-labelledby="workspace-title">
        <template v-if="!activeCourse.personal">
          <h2 id="workspace-title"><Icon name="book"/>课程内容</h2>
          <ul class="topic-list">
            <li v-for="(topic,i) in mathTopics" :key="topic"><b>0{{ i+1 }}</b>{{ topic }}</li>
          </ul>
        </template>
        <template v-else>
          <h2 id="workspace-title"><Icon name="folder"/>课程资料</h2>
          <MaterialImporter :key="activeCourse.courseId" :course-id="activeCourse.courseId" />
        </template>
      </section>

      <section v-if="activeSection === 'content'" class="practice surface" aria-labelledby="practice-title">
        <h2 id="practice-title"><Icon name="pencil"/>课程练习</h2>
        <PracticeRunner :practice-count="practiceCount" :key="activeCourse.courseId" :course-id="activeCourse.courseId" :user-id="userId"
          @review="openSection('review')" @back="openCourse(null)" />
      </section>
    </template>


    <template v-else>
      <header class="hero">
        <div>
          <h1 ref="pageTitle" tabindex="-1">我的课程</h1>
          <p role="status">{{ busy ? '正在同步课程…' : selected.length ? '已加入 ' + selected.length + ' 门课程，今天从哪一门开始？' : '选一门感兴趣的课，或上传自己的课件。' }}</p>
          <button class="button-primary" :disabled="busy" @click="showForm()"><Icon name="plus"/>新建个人课程</button>
        </div>
      </header>
      <section class="shelf" v-for="(list,i) in [selected,catalog]" :key="i">
        <h2><Icon :name="i?'grid':'book'"/>{{ i ? '可选课程' : '继续学习' }} <small>{{ list.length }}</small></h2>
        <p v-if="!list.length && !busy" class="workspace-empty">{{ i ? '已加入全部预置课程。' : '还没有课程，从下方选一门开始吧。' }}</p>
        <ul class="catalog">
          <li v-for="c in list" :key="c.courseId" class="course-row" :data-id="c.courseId">
            <div class="cover">
              <span>{{ c.personal ? '个人课程' : '预置课程' }}</span>
              <SubjectArt :id="c.courseId"/>
            </div>
            <div class="card-body">
              <h3>{{ title(c) }}</h3>
              <p>{{ summaries[c.courseId] || '个人课件与学习计划' }}</p>
              <div class="actions">
                <button v-if="c.selected" class="button-secondary" :disabled="busy" @click="openCourse(c)">进入课程 <Icon name="go" :size="16"/></button>
                <button v-if="!c.personal" :class="c.selected ? 'subtle' : 'button-secondary'" :disabled="busy" @click="select(c)"><Icon :name="c.selected?'close':'plus'" :size="17"/>{{ c.selected ? '移除' : '加入课程' }}</button>
                <template v-else>
                  <button class="subtle" aria-label="重命名" title="重命名" :disabled="busy" @click="showForm(c)"><Icon name="pencil" :size="18"/></button>
                  <button class="subtle" aria-label="删除" title="删除" :disabled="busy" @click="remove(c)"><Icon name="trash" :size="18"/></button>
                </template>
              </div>
            </div>
          </li>
        </ul>
      </section>
      <dialog ref="modal" aria-labelledby="form-title" @close="error=''">
        <form @submit.prevent="create">
          <h2 id="form-title"><Icon name="folder"/>{{ editing ? '重命名课程' : '新建个人课程' }}</h2>
          <p v-if="!editing">创建后可上传 PDF 或 PPTX，按页整理课程资料。</p>
          <label for="course-name">课程名称</label>
          <input id="course-name" ref="input" v-model="draft" maxlength="60" required placeholder="例如，线性代数"/>
          <p v-if="error" role="alert">{{ error }}</p>
          <div class="actions">
            <button type="button" class="subtle" :disabled="busy" @click="modal?.close()">取消</button>
            <button class="button-primary" :disabled="busy">{{ editing ? '保存名称' : '创建并进入' }}</button>
          </div>
        </form>
      </dialog>
    </template>
  </main>
</template>

<style scoped>
.course-hub { padding-block:clamp(1.4rem,3vw,2.5rem) 3.75rem; }
.hero,.page-heading { overflow:hidden; display:flex; align-items:center; justify-content:space-between; border-radius:24px; }
.hero { background:linear-gradient(90deg,#e0ecff 56%,transparent 73%),url('../../assets/campus.svg') right 11% / 46% auto no-repeat,#e0ecff; padding:clamp(1.6rem,3vw,2.65rem); }
.hero p { margin:.3rem 0 1.35rem; color:#3f5d83; }
.shelf { margin-top:2.1rem; }
h2 { display:flex; align-items:center; gap:.6rem; margin-bottom:1rem; }
h2 svg { color:var(--color-accent); }
h2 small { font-size:.8rem; background:#e2eaff; padding:.1rem .58rem; border-radius:50px; color:var(--color-accent); }
.catalog,.topic-list { margin:0; padding:0; list-style:none; display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:1.35rem; }
.course-row { border-radius:20px; overflow:hidden; box-shadow:var(--shadow); background:white; border:1px solid var(--color-rule); display:flex; flex-direction:column; }
@media(min-width:661px){
  .catalog:has(> :only-child) { grid-template-columns:1fr; }
  .catalog:has(> :nth-child(2):last-child) { grid-template-columns:1fr 1fr; }
  .course-row:only-child { display:grid; grid-template-columns: 27% 1fr; }
  .course-row:only-child .cover { height:100%; position:relative; }
  .course-row:only-child .cover .art { position:absolute; inset:0; margin:auto 0 auto 8%; height:130px; }
  .course-row:only-child .card-body { display:grid; grid-template-columns:1fr auto; align-content:center; min-height:145px; gap:0 1rem; }
  .course-row:only-child .card-body p { margin-bottom:0; }
  .course-row:only-child .actions { grid-column:2; grid-row:1/3; margin-block:auto; }
}
.course-row:hover { border-color:#bbcff6; box-shadow:0 9px 23px #4160ac1a; }
[data-id] { --tint:#ffedc8; --tone:#9a530e; }
[data-id="physics"] { --tint:#e8e0ff; --tone:#643fb2; }
[data-id="data-structures"] { --tint:#ccf4e8; --tone:#126d5a; }
[data-id="sample-course"] { --tint:#d7e6ff; --tone:#3257be; }
.cover,.page-heading { background:radial-gradient(circle at 0 115%,#fff9 0 21%,transparent 21.4%),radial-gradient(circle at 100% 0,#ffffff6e 0 23%,transparent 23.4%),var(--tint); color:var(--tone); }
.cover { position:relative; height:135px; padding:4px; }
.cover span { position:absolute; left:15px; top:14px; font-size:.76rem; background:#ffffffe8; padding:.23rem .65rem; border-radius:20px; font-weight:650; }
.cover .art { margin-left:8%; }
.card-body { padding:1.15rem 1.3rem; flex:1; display:flex; flex-direction:column; }
h3 { font-size:1.2rem; }
.card-body p,dialog p { color:var(--color-muted); font-size:.9rem; margin:.35rem 0 1.1rem; }
.actions { display:flex; gap:.35rem; flex-wrap:wrap; align-items:center; margin-top:auto; }
.actions .button-secondary { margin-right:auto; padding:.45rem .95rem; }
.subtle { color:var(--color-muted); font-size:.88rem; }
.subtle:hover { background:#f3f6fd; color:var(--color-ink); }
.workspace-empty { padding:1.25rem; text-align:center; border-radius:15px; border:1px dashed var(--color-field); color:var(--color-muted); }
dialog { width:min(420px,92vw); border:none; color:inherit; border-radius:22px; padding:1.8rem; box-shadow:var(--shadow); }
dialog::backdrop { background:#132c5555; backdrop-filter:blur(3px); }
dialog input { display:block; width:100%; margin:.55rem 0 1.4rem; }
dialog .actions { justify-content:flex-end; }
.back-link { margin-bottom:.5rem; }
.page-heading { padding:.6rem clamp(1rem,3vw,2.5rem); gap:.7rem; }
.page-heading h1 { color:var(--color-ink); }
.page-heading p { margin:.2rem 0; font-size:.9rem; }
.page-heading .art { width:min(32%,220px); height:auto; }
.workspace-nav { display:flex; flex-wrap:wrap; gap:.5rem; margin:1.4rem 0; }
.workspace-tab { color:var(--color-muted); padding:.65rem 1rem; }
.workspace-tab:hover { background:#e5edfc; }
.workspace-tab--current,.workspace-tab--current:hover { color:white; background:var(--color-accent); }
.topic-list li { display:flex; gap:.7rem; align-items:center; background:var(--color-page); padding:1rem; border-radius:12px; font-size:.94rem; }
.topic-list b { color:#4070da; }
.practice { margin-top:1.5rem; }
@media(max-width:960px){ .catalog { grid-template-columns:repeat(2,minmax(0,1fr)); } }
@media(max-width:660px){
 .catalog,.topic-list { grid-template-columns:1fr; gap:1rem; }
 .hero { padding:1.35rem; background-image:linear-gradient(90deg,#e0ecff 40%,transparent 66%),url('../../assets/campus.svg'); background-size:auto, 82% auto; background-position:center, 210% 14%; }
 .hero p { max-width:55%; font-size:.85rem; }
 .hero button { font-size:.85rem; padding:.45rem .8rem; }
 .workspace-nav { display:grid; grid-template-columns:1fr 1fr; gap:.25rem; }
 .workspace-tab { flex:1; padding:.45rem .25rem; gap:.25rem; font-size:.86rem; white-space:nowrap; }
 .workspace-tab svg { width:16px; }
 .page-heading { padding-block:1.1rem; }
}
</style>
