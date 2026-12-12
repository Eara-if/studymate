<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import {
  type ConsentKey,
  type Contribution,
  consentDescriptions,
  consentLabels,
  nicknameLimit,
  readContributions,
  readSettings,
  saveContributions,
  saveSettings,
} from './samples'

const settings = ref(readSettings())
const contributions = ref<Contribution[]>(readContributions())
const nicknameDraft = ref(settings.value.nickname)
const error = ref('')
const liveMessage = ref('')
const showExitModal = ref(false)
const exitConfirm = ref<HTMLButtonElement | null>(null)

const consentKeys = computed(() => Object.keys(consentLabels) as ConsentKey[])

function persistSettings() {
  saveSettings(settings.value)
}

function persistContributions() {
  saveContributions(contributions.value)
}

function announce(message: string) {
  liveMessage.value = message
}

function enable() {
  error.value = ''
  settings.value.enabled = true
  nicknameDraft.value = settings.value.nickname
  persistSettings()
  announce('已开启社群，请逐项授权。')
}

function openExit() {
  error.value = ''
  showExitModal.value = true
  nextTick(() => exitConfirm.value?.focus())
}

function closeExit() {
  showExitModal.value = false
}

function disableConsents() {
  settings.value.enabled = false
  settings.value.consents = { share: false, comment: false, ranking: false }
  persistSettings()
}

function exitKeepShares() {
  disableConsents()
  closeExit()
  announce('已退出社群，已公开的分享保留。')
}

function exitReverseAll() {
  disableConsents()
  contributions.value = contributions.value.map((c) => (c.status === 'published' ? { ...c, status: 'reversed' } : c))
  persistContributions()
  closeExit()
  announce('已退出社群并冲正全部贡献。')
}

function setNickname() {
  error.value = ''
  const name = nicknameDraft.value.trim()
  if (!name) {
    error.value = '请输入公开昵称。'
    return
  }
  if (name.length > nicknameLimit) {
    error.value = `昵称最多 ${nicknameLimit} 个字符。`
    return
  }
  settings.value.nickname = name
  persistSettings()
  announce('昵称已保存。')
}

function toggleConsent(key: ConsentKey, event: Event) {
  const checked = (event.target as HTMLInputElement).checked
  settings.value.consents[key] = checked
  error.value = ''
  persistSettings()
}

function setContributionStatus(contributionId: string, status: Contribution['status']) {
  contributions.value = contributions.value.map((c) => (c.contributionId === contributionId ? { ...c, status } : c))
  persistContributions()
}

function reverse(contribution: Contribution) {
  setContributionStatus(contribution.contributionId, 'reversed')
  announce(`${contribution.title} 已冲正。`)
}

function kindLabel(kind: ConsentKey): string {
  return consentLabels[kind]
}
</script>

<template>
  <div class="community-panel">
    <header class="community-head">
      <h2>可选社群</h2>
      <p class="status-badge" :class="settings.enabled ? 'is-on' : 'is-off'">
        {{ settings.enabled ? '已启用' : '默认关闭' }}
      </p>
    </header>

    <p class="privacy-note">公开昵称不等于匿名，不会显示邮箱、成绩或私人资料；学习成绩不受社群影响。</p>

    <template v-if="!settings.enabled">
      <p class="workspace-empty">社群默认关闭。开启后可分别授权分享、评论与榜单。</p>
      <button type="button" class="button-primary" @click="enable">开启社群</button>
    </template>

    <template v-else>
      <section class="consent-section" aria-labelledby="consent-title">
        <h3 id="consent-title">授权与昵称</h3>

        <div class="field">
          <label class="field-label" for="community-nickname">公开昵称</label>
          <div class="nickname-row">
            <input
              id="community-nickname"
              v-model="nicknameDraft"
              type="text"
              class="text-input"
              :maxlength="nicknameLimit"
              placeholder="例如 小桐"
            />
            <button type="button" class="button-secondary" @click="setNickname">保存昵称</button>
          </div>
        </div>

        <fieldset class="consent-group">
          <legend class="field-label">逐项授权（分开生效）</legend>
          <label v-for="key in consentKeys" :key="key" class="consent-option">
            <input type="checkbox" :checked="settings.consents[key]" @change="toggleConsent(key, $event)" />
            <span class="consent-text">
              <strong>{{ consentLabels[key] }}</strong>
              <span class="consent-desc">{{ consentDescriptions[key] }}</span>
            </span>
          </label>
        </fieldset>
      </section>

      <section class="contributions" aria-labelledby="contributions-title">
        <h3 id="contributions-title">我的公开贡献</h3>
        <ul v-if="contributions.length" class="contribution-list">
          <li v-for="c in contributions" :key="c.contributionId" class="contribution-item">
            <div class="contribution-main">
              <span class="badge">{{ kindLabel(c.kind) }}</span>
              <strong>{{ c.title }}</strong>
              <p class="contribution-status" :class="c.status === 'reversed' ? 'is-reversed' : 'is-published'">
                {{ c.status === 'reversed' ? '已冲正' : '已发布' }}
              </p>
            </div>
            <button v-if="c.status === 'published'" type="button" class="text-action" @click="reverse(c)">冲正</button>
          </li>
        </ul>
        <p v-else class="workspace-empty">还没有公开贡献。</p>
      </section>

      <button type="button" class="button-secondary" @click="openExit">退出社群</button>
    </template>

    <p v-if="error" class="error-text" role="alert">{{ error }}</p>

    <div v-if="showExitModal" class="modal-overlay" @click.self="closeExit">
      <div class="modal" role="dialog" aria-modal="true" aria-labelledby="exit-title">
        <h3 id="exit-title">退出社群</h3>
        <p>退出后不再参与分享、评论和榜单。已公开的分享默认保留；退出榜单不会删除你的分享，删除分享需要单独操作。</p>
        <div class="modal-actions">
          <button ref="exitConfirm" type="button" class="button-primary" @click="exitKeepShares">退出（保留公开分享）</button>
          <button type="button" class="button-secondary" @click="exitReverseAll">退出并冲正全部贡献</button>
          <button type="button" class="text-action" @click="closeExit">取消</button>
        </div>
      </div>
    </div>

    <p class="visually-hidden" role="status" aria-live="polite">{{ liveMessage }}</p>
  </div>
</template>

<style scoped>
.community-panel {
  display: grid;
  gap: 1rem;
  max-inline-size: 46rem;
}

.community-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 0.5rem 1rem;
  padding-block-end: 0.75rem;
  border-block-end: 2px solid var(--color-accent);
}

.community-head h2,
.community-head h3,
.community-panel h3 {
  margin: 0;
  font-family: var(--font-heading);
}

.community-head h2 {
  font-size: clamp(1.4rem, 3vw, 2rem);
}

.community-panel h3 {
  font-size: 1.15rem;
}

.status-badge {
  margin: 0;
  padding: 0.1rem 0.55rem;
  border-radius: var(--control-radius);
  font-size: 0.85rem;
  font-weight: 700;
}

.status-badge.is-on {
  background: #e4efe7;
  color: #2f6b3f;
}

.status-badge.is-off {
  background: var(--color-accent-wash);
  color: var(--color-muted);
}

.privacy-note,
.workspace-empty,
.consent-desc,
.contribution-status {
  color: var(--color-muted);
  font-size: 0.9rem;
}

.consent-section,
.contributions {
  display: grid;
  gap: 0.75rem;
  padding-block-start: 0.5rem;
}

.field {
  display: grid;
  gap: 0.4rem;
}

.field-label {
  font-size: 0.9rem;
  font-weight: 650;
}

.nickname-row {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.text-input {
  flex: 1 1 14rem;
  min-height: 2.75rem;
  padding: 0.6rem 0.75rem;
  border: 1px solid var(--color-field);
  border-radius: var(--control-radius);
  background: var(--color-surface);
  color: var(--color-ink);
  font: inherit;
}

.consent-group {
  display: grid;
  gap: 0.5rem;
  margin: 0;
  padding: 0;
  border: 0;
}

.consent-option {
  display: flex;
  align-items: flex-start;
  gap: 0.6rem;
  padding: 0.6rem;
  border: 1px solid var(--color-rule);
  border-radius: var(--control-radius);
}

.consent-option input {
  margin-block-start: 0.2rem;
}

.consent-text {
  display: grid;
  gap: 0.1rem;
}

.contribution-list {
  margin: 0;
  padding: 0;
  border-block-start: 1px solid var(--color-rule);
  list-style: none;
}

.contribution-item {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 1rem;
  padding-block: 0.85rem;
  border-block-end: 1px solid var(--color-rule);
}

.contribution-main {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
}

.badge {
  padding: 0.05rem 0.45rem;
  border: 1px solid var(--color-rule);
  border-radius: var(--control-radius);
  background: var(--color-accent-wash);
  color: var(--color-accent);
  font-size: 0.78rem;
  font-weight: 700;
}

.contribution-status {
  margin: 0;
  inline-size: 100%;
}

.contribution-status.is-published {
  color: #2f6b3f;
}

.contribution-status.is-reversed {
  color: var(--color-muted);
}

.error-text {
  color: var(--color-danger);
  font-size: 0.9rem;
}

.modal-overlay {
  position: fixed;
  inset: 0;
  display: grid;
  place-items: center;
  padding: 1rem;
  background: rgb(0 0 0 / 0.35);
  z-index: 10;
}

.modal {
  display: grid;
  gap: 0.75rem;
  max-inline-size: 30rem;
  padding: 1.5rem;
  border: 1px solid var(--color-rule);
  border-radius: var(--control-radius);
  background: var(--color-surface);
}

.modal h3 {
  margin: 0;
  font-family: var(--font-heading);
  font-size: 1.3rem;
}

.modal p {
  margin: 0;
}

.modal-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.6rem;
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
</style>
