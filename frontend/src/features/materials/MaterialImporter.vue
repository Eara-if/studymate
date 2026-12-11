<script setup lang="ts">
import { ref } from 'vue'
import {
  type MaterialKind,
  type MaterialRecord,
  type ProcessingStatus,
  classifyMaterial,
  kindFromName,
  readMaterials,
  sampleFixtures,
  saveMaterials,
  validateUpload,
} from './samples'

const materials = ref<MaterialRecord[]>(readMaterials())
const fileInput = ref<HTMLInputElement | null>(null)
const error = ref('')
const liveMessage = ref('')

function persist() {
  saveMaterials(materials.value)
}

function announce(message: string) {
  liveMessage.value = message
}

function formatSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  return `${Math.max(1, Math.round(bytes / 1024))} KB`
}

function unitLabel(material: MaterialRecord): string {
  return material.kind === 'pptx' ? '张' : '页'
}

function statusLabel(material: MaterialRecord): string {
  switch (material.status) {
    case 'uploading':
      return '上传中'
    case 'processing':
      return '解析中'
    case 'completed':
      return material.failedPages.length ? '已完成（部分页面失败）' : '已完成'
    case 'failed':
      return '失败'
  }
}

function statusClass(status: ProcessingStatus): string {
  return `status-${status}`
}

function wait(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

function addRecord(record: MaterialRecord) {
  if (materials.value.some((m) => m.materialId === record.materialId)) {
    error.value = '这个资料已经在课程里了。'
    return
  }
  error.value = ''
  materials.value.push(record)
  persist()
  announce(`${record.name} 已加入。`)
}

function addSample(fixture: MaterialRecord) {
  addRecord({ ...fixture, input: fixture.input ? { ...fixture.input } : undefined })
}

// 上传 → 解析 → 终态；用固定响应模拟真实解析（联调前）。
async function resolveRecord(record: MaterialRecord) {
  if (!record.input) return
  record.status = 'uploading'
  persist()
  await wait(350)
  record.status = 'processing'
  persist()
  await wait(450)

  const result = classifyMaterial(record.input)
  record.status = result.status
  record.warnings = result.warnings
  record.failedPages = result.failedPages
  record.availableSources = result.availableSources
  record.reason = result.reason
  persist()
  announce(`${record.name}：${result.status === 'completed' ? '解析完成' : '解析失败'}。`)
}

async function onFileChange(event: Event) {
  error.value = ''
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return

  const kind = kindFromName(file.name)
  const reject = validateUpload(file.name, file.size)
  if (reject) {
    error.value = reject
    input.value = ''
    fileInput.value?.focus()
    return
  }

  // 预览阶段无法真实抽取文字，使用固定响应演示「部分成功」。
  const pageCount = kind === 'pptx' ? 14 : 12
  const textLocations = Array.from({ length: pageCount }, (_, i) => i + 1).filter((p) => p !== 9)
  const record: MaterialRecord = {
    materialId: `m-${Date.now()}`,
    name: file.name,
    kind: kind as MaterialKind,
    sizeBytes: file.size,
    pageCount,
    status: 'uploading',
    warnings: [],
    failedPages: [],
    availableSources: [],
    input: { kind: kind as MaterialKind, sizeBytes: file.size, pageCount, textLocations },
  }
  addRecord(record)
  input.value = ''
  await resolveRecord(record)
}

function retry(record: MaterialRecord) {
  error.value = ''
  return resolveRecord(record)
}

function remove(record: MaterialRecord) {
  materials.value = materials.value.filter((m) => m.materialId !== record.materialId)
  persist()
  announce(`${record.name} 已删除。`)
}
</script>

<template>
  <div class="material-importer">
    <p class="hint">支持 PDF / PPTX，单个文件不超过 20 MB、200 页/张。</p>

    <div class="upload-row">
      <input
        id="material-file"
        ref="fileInput"
        class="visually-hidden"
        type="file"
        accept=".pdf,.pptx,application/pdf,application/vnd.openxmlformats-officedocument.presentationml.presentation"
        @change="onFileChange"
      />
      <label for="material-file" class="button-primary file-label">选择文件并解析</label>
      <span class="samples-label">或用样例演示：</span>
      <button
        v-for="fixture in sampleFixtures"
        :key="fixture.materialId"
        class="text-action sample-link"
        type="button"
        @click="addSample(fixture)"
      >
        {{ fixture.name }}
      </button>
    </div>

    <p v-if="error" class="error-text" role="alert">{{ error }}</p>

    <ul v-if="materials.length" class="material-list" aria-label="已上传资料">
      <li v-for="material in materials" :key="material.materialId" class="material-row">
        <div class="material-main">
          <div class="material-title">
            <span class="kind-badge">{{ material.kind.toUpperCase() }}</span>
            <strong>{{ material.name }}</strong>
          </div>
          <p class="material-meta">{{ formatSize(material.sizeBytes) }} · {{ material.pageCount }} {{ unitLabel(material) }}</p>

          <p class="status-line" :class="statusClass(material.status)">
            <span class="status-dot" aria-hidden="true"></span>
            {{ statusLabel(material) }}
          </p>

          <template v-if="material.status === 'completed'">
            <p v-if="material.availableSources.length" class="sources">
              可用来源：{{ material.availableSources.map((p) => `第 ${p} ${unitLabel(material)}`).join('、') }}
            </p>
            <p v-if="material.failedPages.length" class="failed-pages">
              失败{{ unitLabel(material) }}：{{ material.failedPages.map((p) => `第 ${p} ${unitLabel(material)}`).join('、') }}
            </p>
            <p v-if="material.warnings.length" class="warning-text">{{ material.warnings.join('；') }}</p>
          </template>
          <p v-if="material.status === 'failed' && material.reason" class="error-text">{{ material.reason }}</p>
        </div>

        <div class="material-actions">
          <button v-if="material.status === 'failed'" class="button-secondary" type="button" @click="retry(material)">重试</button>
          <button class="text-action" type="button" @click="remove(material)">删除</button>
        </div>
      </li>
    </ul>
    <p v-else class="workspace-empty">还没有资料，选择文件或用一个样例开始。</p>

    <p class="visually-hidden" role="status" aria-live="polite">{{ liveMessage }}</p>
  </div>
</template>

<style scoped>
.material-importer {
  display: grid;
  gap: 1rem;
  max-inline-size: 46rem;
}

.hint,
.material-meta,
.sources,
.failed-pages,
.warning-text,
.workspace-empty,
.samples-label {
  color: var(--color-muted);
  font-size: 0.9rem;
}

.hint {
  margin-block-end: 0.25rem;
}

.upload-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.6rem 0.9rem;
}

.sample-link {
  font-size: 0.9rem;
}

.visually-hidden {
  position: absolute;
  inline-size: 1px;
  block-size: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
  border: 0;
}

input.visually-hidden:focus-visible + label {
  outline: 2px solid var(--color-focus);
  outline-offset: 3px;
}

.error-text {
  color: var(--color-danger);
  font-size: 0.9rem;
}

.material-list {
  margin: 0;
  padding: 0;
  border-block-start: 1px solid var(--color-rule);
  list-style: none;
}

.material-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: start;
  gap: 1rem;
  padding-block: 1.1rem;
  border-block-end: 1px solid var(--color-rule);
}

.material-title {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
}

.kind-badge {
  padding: 0.05rem 0.4rem;
  border: 1px solid var(--color-rule);
  border-radius: var(--control-radius);
  background: var(--color-accent-wash);
  color: var(--color-accent);
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.04em;
}

.material-meta {
  margin-block-start: 0.25rem;
}

.status-line {
  display: flex;
  align-items: center;
  margin-block-start: 0.5rem;
  font-weight: 650;
}

.status-dot {
  inline-size: 0.55rem;
  block-size: 0.55rem;
  border-radius: 50%;
  margin-inline-end: 0.4rem;
  background: currentColor;
}

.status-uploading,
.status-processing {
  color: var(--color-muted);
}

.status-completed {
  color: #2f6b3f;
}

.status-failed {
  color: var(--color-danger);
}

.sources,
.failed-pages {
  margin-block-start: 0.4rem;
}

.warning-text {
  margin-block-start: 0.4rem;
}

.material-actions {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 0.35rem;
}

.workspace-empty {
  margin-block-start: 0.5rem;
}

@media (max-width: 32rem) {
  .material-row {
    grid-template-columns: minmax(0, 1fr);
  }

  .material-actions {
    flex-direction: row;
  }
}
</style>
