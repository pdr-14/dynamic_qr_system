<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, copyText } from '../api'
import { toast } from '../toast'
import Icon from '../components/Icon.vue'
import QrDesigner from '../components/QrDesigner.vue'
import StatsPanel from '../components/StatsPanel.vue'
import ConfirmDeleteDialog from '../components/ConfirmDeleteDialog.vue'
import FileDrop from '../components/FileDrop.vue'
import TagInput from '../components/TagInput.vue'

const props = defineProps({ id: { type: String, required: true } })
const route = useRoute()
const router = useRouter()

const link = ref(null)
const form = ref({})
const saving = ref(false)
const error = ref('')
const tab = ref('design')
const deleting = ref(false)

const knownTags = ref([])

const isQr = computed(() => link.value?.kind === 'qr')
const listRoute = computed(() => (isQr.value ? { name: 'qr' } : { name: 'links' }))

/** Only the fields that differ from the saved link. */
const changes = computed(() => {
  const l = link.value
  const f = form.value
  if (!l) return {}
  const out = {}
  if (f.source === 'file') {
    if (f.file && f.file.id !== l.file?.id) out.file_id = f.file.id
  } else if (f.target_url.trim() && (l.file || f.target_url.trim() !== l.target_url)) {
    out.target_url = normalizeUrl(f.target_url)
  }
  if (f.slug !== l.slug) out.slug = f.slug
  if (f.title !== l.title) out.title = f.title
  if (f.tags.join(',') !== l.tags.join(',')) out.tags = f.tags
  return out
})
const dirty = computed(() => Object.keys(changes.value).length > 0)

function normalizeUrl(raw) {
  const v = raw.trim()
  return /^[a-z][a-z0-9+.-]*:\/\//i.test(v) ? v : `https://${v}`
}

function fillForm(l) {
  form.value = {
    source: l.file ? 'file' : 'url',
    target_url: l.target_url,
    file: l.file,
    slug: l.slug,
    title: l.title,
    tags: [...l.tags],
  }
}

api('tags').then((t) => (knownTags.value = t.map((x) => x.tag))).catch(() => {})

async function load() {
  try {
    link.value = await api(`links/${props.id}`)
    fillForm(link.value)
    tab.value = link.value.kind === 'qr' ? 'design' : 'stats'
    // Keep the URL consistent with the link type (/qr/:id vs /links/:id).
    const want = link.value.kind === 'qr' ? 'qr-detail' : 'link-detail'
    if (route.name !== want) router.replace({ name: want, params: { id: props.id } })
  } catch (e) {
    toast(e.message, 'err')
    router.push({ name: 'qr' })
  }
}
watch(() => props.id, load, { immediate: true })

async function patch(body, message) {
  link.value = await api(`links/${props.id}`, { method: 'PATCH', body })
  fillForm(link.value)
  if (message) toast(message)
}

async function save() {
  error.value = ''
  if (form.value.source === 'file' && !form.value.file) {
    error.value = 'Choose a file to upload'
    return
  }
  if (form.value.source === 'url' && !form.value.target_url.trim()) {
    error.value = 'Enter the destination URL'
    return
  }
  saving.value = true
  try {
    await patch(changes.value, 'Changes saved')
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

async function toggleActive() {
  try {
    await patch({ active: !link.value.active }, link.value.active ? 'Paused. Visitors now see a 404 page.' : 'Activated')
  } catch (e) {
    toast(e.message, 'err')
  }
}

async function convertToQr() {
  try {
    await patch({ kind: 'qr' }, 'Converted to a QR code')
    tab.value = 'design'
    router.replace({ name: 'qr-detail', params: { id: props.id } })
  } catch (e) {
    toast(e.message, 'err')
  }
}

async function copy() {
  toast((await copyText(link.value.short_url)) ? 'Link copied' : 'Copy failed')
}
</script>

<template>
  <div v-if="link" class="stack">
    <RouterLink :to="listRoute" class="back small"><Icon name="back" size="14" /> {{ isQr ? 'QR Codes' : 'Short Links' }}</RouterLink>

    <section class="head">
      <div class="icon-box"><Icon :name="isQr ? 'qr' : 'link'" size="20" /></div>
      <div class="grow title-block">
        <div class="row tight">
          <h1 class="truncate">{{ link.title || link.slug }}</h1>
          <span class="badge" :class="{ on: link.active }">{{ link.active ? 'Active' : 'Paused' }}</span>
        </div>
        <a :href="link.short_url" target="_blank" rel="noopener" class="mono small link">{{ link.short_url }}</a>
      </div>
      <div class="row actions">
        <button class="btn" @click="copy"><Icon name="copy" size="14" /> Copy</button>
        <a class="btn" :href="link.short_url" target="_blank" rel="noopener"><Icon name="external" size="14" /> Open</a>
        <button class="btn" @click="toggleActive"><Icon :name="link.active ? 'pause' : 'play'" size="14" /> {{ link.active ? 'Pause' : 'Activate' }}</button>
        <button v-if="!isQr" class="btn" @click="convertToQr"><Icon name="qr" size="14" /> Make QR code</button>
        <button class="btn danger" @click="deleting = true"><Icon name="trash" size="14" /> Delete</button>
      </div>
    </section>

    <form class="card stack" @submit.prevent="save">
      <div class="row">
        <div class="grow">
          <h2>Destination</h2>
          <p class="muted small sub">
            <template v-if="!isQr">Change where this short link goes.</template>
            <template v-else-if="link.qr_style?.encode === 'direct' && !link.file">This QR code contains the destination URL directly, so codes already printed keep the old address. Switch QR content to "Short link" to make it editable.</template>
            <template v-else>Change where this QR code goes. Printed codes update instantly.</template>
          </p>
        </div>
        <span class="muted small">{{ link.clicks }} total {{ isQr ? 'scans' : 'clicks' }}</span>
      </div>
      <div class="segmented src" role="radiogroup" aria-label="Destination type">
        <button type="button" role="radio" :aria-checked="form.source === 'url'" :class="{ on: form.source === 'url' }" @click="form.source = 'url'">Website link</button>
        <button type="button" role="radio" :aria-checked="form.source === 'file'" :class="{ on: form.source === 'file' }" @click="form.source = 'file'">File (PDF / image)</button>
      </div>
      <label v-if="form.source === 'url'" class="field">
        Destination URL
        <input v-model="form.target_url" type="text" inputmode="url" autocapitalize="off" autocorrect="off" spellcheck="false" placeholder="https://example.com/your/long/url" />
      </label>
      <div v-else class="field">
        File
        <FileDrop v-model="form.file" @error="(m) => (error = m)" />
        <span class="muted small hint-line">
          Visitors see this file at the short link. Upload a new version anytime{{ isQr ? ' and printed codes show it right away' : '' }}.
        </span>
      </div>
      <p v-if="link.file && form.source === 'url'" class="warn">Saving with a website link removes the uploaded file “{{ link.file.name }}”.</p>
      <p v-else-if="link.file && form.file && form.file.id !== link.file.id" class="warn">Saving replaces “{{ link.file.name }}” with “{{ form.file.name }}”.</p>
      <div class="two">
        <label class="field">
          Slug
          <input v-model="form.slug" type="text" maxlength="64" required class="mono" />
        </label>
        <label class="field">
          Title
          <input v-model="form.title" type="text" maxlength="200" placeholder="Untitled" />
        </label>
      </div>
      <div class="field">
        Tags
        <TagInput v-model="form.tags" :suggestions="knownTags" />
      </div>
      <p v-if="form.slug !== link.slug" class="warn">
        Changing the slug changes the short URL{{ isQr ? ', so QR codes already printed will stop working' : '' }}.
      </p>
      <p v-if="error" class="error">{{ error }}</p>
      <div class="row">
        <button class="btn primary" :disabled="saving || !dirty">{{ saving ? 'Saving…' : 'Save changes' }}</button>
        <button v-if="dirty" type="button" class="btn ghost" @click="fillForm(link)">Discard</button>
      </div>
    </form>

    <div v-if="isQr" class="segmented tabs">
      <button :class="{ on: tab === 'design' }" @click="tab = 'design'"><Icon name="palette" size="14" /> Design</button>
      <button :class="{ on: tab === 'stats' }" @click="tab = 'stats'"><Icon name="chart" size="14" /> Analytics</button>
    </div>
    <h2 v-else class="section-title">Analytics</h2>

    <QrDesigner v-if="isQr && tab === 'design'" :link="link" @saved="(l) => (link = l)" />
    <StatsPanel v-else :link-id="link.id" />

    <ConfirmDeleteDialog v-if="deleting" :link="link" @close="deleting = false" @deleted="router.push(listRoute)" />
  </div>
</template>

<style scoped>
.back { display: inline-flex; align-items: center; gap: 6px; color: var(--muted); justify-self: start; }
.back:hover { color: var(--text); }
.head { display: flex; gap: 14px; align-items: center; flex-wrap: wrap; }
.icon-box {
  width: 44px; height: 44px; border-radius: 10px; display: grid; place-items: center; flex: none;
  background: var(--soft); border: 1px solid var(--border);
}
.title-block { min-width: 200px; }
.tight { gap: 10px; flex-wrap: nowrap; }
.actions { gap: 8px; }
.sub { margin: 2px 0 0; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.tabs, .src { justify-self: start; }
div.field { display: grid; gap: 6px; font-size: 0.8125rem; font-weight: 500; }
.hint-line { font-weight: 400; }
.section-title { margin-top: 4px; }
@media (max-width: 640px) { .two { grid-template-columns: 1fr; } }
</style>
