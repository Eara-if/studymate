<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import Icon from '../../shared/Icon.vue'
import { api, explain } from '../../shared/api'

interface DocumentVersion {
  materialId: string; materialVersionId: string; revision: number; name: string
  kind: 'pdf' | 'pptx'; processingStatus: 'completed' | 'failed'
  failedPages?: number[]; availableSources?: number[]; reason?: string; pageCount: number
}
const props = defineProps<{courseId: string}>()
const root = '/courses/' + encodeURIComponent(props.courseId) + '/materials'
const versions = ref<DocumentVersion[]>([])
const groups = computed(() => {
  const byId = new Map<string,DocumentVersion[]>()
  for (const item of versions.value) {
    const list = byId.get(item.materialId) || []
    list.push(item)
    byId.set(item.materialId, list)
  }
  return [...byId.values()].map(list => list.sort((a,b) => b.revision - a.revision))
})
const progress = ref('')
const error = ref('')
const picker = ref<HTMLInputElement>()
const replacing = ref('')
const source = ref<{ materialVersionId: string; page: number; text: string }>()
const path = (v:DocumentVersion) => root + '/' + v.materialId + '/versions/' + v.materialVersionId

async function load() {
  error.value = ''
  try { versions.value = await api<DocumentVersion[]>(root) }
  catch (e) { error.value = explain(e) }
}
onMounted(load)
function choose(id = '') {
  replacing.value = id
  picker.value?.click()
}
async function upload() {
  const file = picker.value?.files?.[0]
  if (!file || progress.value) return
  picker.value!.value = ''
  if (file.size > 20 * 1024 * 1024) { error.value = '请选择不超过 20 MB 的文件。'; return }
  if (!/\.(pdf|pptx)$/i.test(file.name)) { error.value = '请选择 PDF 或 PPTX。'; return }
  if (!window.confirm('请确认你有权上传并解析「' + file.name + '」。仅在个人课程中保存，本次操作不会调用 AI。')) return
  const params = new URLSearchParams({ filename: file.name })
  if (replacing.value) params.set('materialId', replacing.value)
  error.value = ''
  progress.value = '上传中…'
  try {
    await new Promise<void>((resolve, reject) => {
      const xhr = new XMLHttpRequest()
      xhr.open('POST', '/api' + root + '?' + params)
      xhr.setRequestHeader('Content-Type', 'application/octet-stream')
      xhr.responseType = 'json'
      xhr.upload.onload = () => { progress.value = '正在提取文字…' }
      xhr.onerror = () => reject(new Error('上传中断，请核对资料列表后再试。'))
      xhr.onload = () => xhr.status === 201 ? resolve() :
        reject(new Error(xhr.status === 401 ? '请重新登录。' :
          typeof xhr.response?.detail === 'string' ? xhr.response.detail : '上传失败，请重新选择文件。'))
      xhr.send(file)
    })
    source.value = undefined
    await load()
  } catch (e) { error.value = (e as Error).message }
  finally { progress.value = '' }
}
async function view(v: DocumentVersion, page: number) {
  error.value = ''
  progress.value = '正在读取来源…'
  try { source.value = await api(path(v) + '/pages/' + page) }
  catch (e) { source.value = undefined; error.value = explain(e) }
  finally { progress.value = '' }
}
async function remove(v: DocumentVersion) {
  if (!window.confirm('删除「' + v.name + '」和所有历史版本？删除后不可恢复。')) return
  progress.value = '正在删除…'
  try {
    await api(root + '/' + v.materialId, 'DELETE')
    source.value = undefined
    await load()
  } catch (e) { error.value = explain(e) }
  finally { progress.value = '' }
}
</script>

<template>
  <p>支持 PDF、PPTX，单个文件不超过 20 MB、200 页或张。仅提取可复制的文字。</p>
  <input hidden ref="picker" type="file" accept=".pdf,.pptx" @change="upload" />
  <button class="button-primary" :disabled="!!progress" @click="choose()"><Icon name="upload"/>选择文件并解析</button>
  <span role="status"> {{ progress }}</span>
  <p v-if="error" role="alert">{{ error }} <button class="text-action" @click="load">刷新列表</button></p>
  <p v-else-if="!groups.length && !progress">还没有上传资料。</p>
  <article v-for="list in groups" :key="list[0].materialId">
    <h3>{{ list[0].name }}</h3>
    <details v-for="(v,i) in list" :key="v.materialVersionId" :open="i===0">
      <summary>版本 {{ v.revision }} · {{ i ? v.name + ' · ' : '' }}{{ v.pageCount }} {{ v.kind === 'pdf' ? '页' : '张' }} ·
        {{ v.processingStatus === 'failed' ? '解析失败' : v.failedPages?.length ? '部分成功' : '解析完成' }}</summary>
      <p v-if="v.reason">{{ v.reason }} 请重新选择文件。</p>
      <p v-if="v.failedPages?.length">未提取到文字的位置：{{ v.failedPages.join('、') }}</p>
      <div v-if="v.availableSources" class="pages" aria-label="可用来源">
        <button v-for="n in v.availableSources" :key="n" class="button-secondary" :disabled="!!progress" @click="view(v,n)">第 {{ n }} {{ v.kind === 'pdf' ? '页' : '张' }}</button>
      </div>
      <p v-if="source?.materialVersionId === v.materialVersionId" class="excerpt" role="status">{{ source.page }} · {{ source.text }}</p>
      <a :href="'/api' + path(v) + '/file' + (v.kind === 'pdf' && source?.materialVersionId === v.materialVersionId ? '#page=' + source.page : '')" target="_blank" rel="noopener">查看或下载原件</a>
    </details>
    <button class="text-action" :disabled="!!progress" @click="choose(list[0].materialId)">更换文件并重新解析</button>
    <button class="text-action" :disabled="!!progress" @click="remove(list[0])">删除资料</button>
  </article>
</template>

<style scoped>
article { margin-top: 1rem; border-top: 1px solid var(--color-rule); overflow-wrap: anywhere; }
summary { cursor: pointer; padding-block: .65rem; }
.pages { display: flex; gap: .4rem; flex-wrap: wrap; margin-bottom: .75rem; max-height: 14rem; overflow: auto; }
.excerpt { white-space: pre-wrap; background: var(--color-accent-wash); padding: 1rem; max-height: 20rem; overflow: auto; }
.text-action { margin-right: 1rem; }
a { color: var(--color-accent); }
</style>
