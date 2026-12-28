<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, copyText } from '../api'
import { toast } from '../toast'
import { CONTENT_TYPES, STATIC_ONLY, clone, emptyContent, isStatic, normalizeUrl, same, typeInfo } from '../linkTypes'
import Icon from '../components/Icon.vue'
import QrDesigner from '../components/QrDesigner.vue'
import StatsPanel from '../components/StatsPanel.vue'
import ConfirmDeleteDialog from '../components/ConfirmDeleteDialog.vue'
import FileDrop from '../components/FileDrop.vue'
import TagInput from '../components/TagInput.vue'
import TypePicker from '../components/TypePicker.vue'
import ContentFields from '../components/ContentFields.vue'
import PageEditor from '../components/PageEditor.vue'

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
const isWifi = computed(() => STATIC_ONLY.has(link.value?.type))
const staticCode = computed(() => link.value && isQr.value && isStatic(link.value))

// ---- expiry helpers: the input works in local time, the API in UTC
function toLocalInput(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}
function fromLocalInput(value) {
  return value ? new Date(value).toISOString().replace(/\.\d{3}Z$/, 'Z') : null
}

/** Only the fields that differ from the saved link. */
const changes = computed(() => {
  const l = link.value
  const f = form.value
  if (!l) return {}
  const out = {}
  if (f.type === 'url') {
    const url = f.target_url.trim() ? normalizeUrl(f.target_url) : ''
    if (url && (l.type !== 'url' || url !== l.target_url)) Object.assign(out, { type: 'url', target_url: url })
  } else if (f.type === 'file') {
    if (f.file && f.file.id !== l.file?.id) Object.assign(out, { type: 'file', file_id: f.file.id })
  } else if (l.type !== f.type || !same(f.content, l.content)) {
    Object.assign(out, { type: f.type, content: f.content })
  }
  if (f.slug !== l.slug) out.slug = f.slug
  if (f.title !== l.title) out.title = f.title
  if (f.tags.join(',') !== l.tags.join(',')) out.tags = f.tags
  const exp = fromLocalInput(f.expires)
  if (exp !== (l.expires_at || null)) out.expires_at = exp
  if (f.removePassword) out.password = ''
  else if (f.password) out.password = f.password
  return out
})
const dirty = computed(() => Object.keys(changes.value).length > 0)

const drafts = {}
function fillForm(l) {
  for (const k of Object.keys(drafts)) delete drafts[k]
  form.value = {
    type: l.type,
    target_url: l.target_url,
    file: l.file,
    content: CONTENT_TYPES.has(l.type) ? clone(l.content) : {},
    slug: l.slug,
    title: l.title,
    tags: [...l.tags],
    expires: toLocalInput(l.expires_at),
    password: '',
    removePassword: false,
    showPassword: false,
  }
}
function pickType(type) {
  const f = form.value
  if (type === f.type) return
  if (CONTENT_TYPES.has(f.type)) drafts[f.type] = f.content
  f.content = drafts[type] || (type === link.value.type ? clone(link.value.content) : emptyContent(type))
  f.type = type
  error.value = ''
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
  const f = form.value
  if (f.type === 'file' && !f.file) return (error.value = 'Choose a file to upload')
  if (f.type === 'url' && !f.target_url.trim()) return (error.value = 'Enter the destination URL')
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

const destinationHint = computed(() => {
  const l = link.value
  if (isWifi.value) return 'Wi-Fi codes hold the network details themselves, so codes already printed keep the old details.'
  if (staticCode.value) return 'This QR code holds its content directly, so codes already printed keep the old content. Switch QR content to "Short link" in the designer to make it editable.'
  if (!isQr.value) return 'Change what this short link opens.'
  return l.type === 'page' ? 'Edit your page. Printed codes show the changes instantly.' : 'Change what this QR code opens. Printed codes update instantly.'
})
</script>

<template>
  <div v-if="link" class="stack">
    <RouterLink :to="listRoute" class="back small"><Icon name="back" size="14" /> {{ isQr ? 'QR Codes' : 'Short Links' }}</RouterLink>

    <section class="head">
      <div class="icon-box"><Icon :name="isQr ? 'qr' : typeInfo(link.type).icon" size="20" /></div>
      <div class="grow title-block">
        <div class="row tight">
          <h1 class="truncate">{{ link.title || link.slug }}</h1>
          <span class="badge" :class="{ on: link.active && !link.expired }">{{ !link.active ? 'Paused' : link.expired ? 'Expired' : 'Active' }}</span>
          <span v-if="link.has_password" class="badge" title="Visitors need a password"><Icon name="lock" size="11" /> Password</span>
        </div>
        <span v-if="isWifi" class="muted small">Static Wi-Fi code</span>
        <a v-else :href="link.short_url" target="_blank" rel="noopener" class="mono small link">{{ link.short_url }}</a>
      </div>
      <div class="row actions">
        <template v-if="!isWifi">
          <button class="btn" @click="copy"><Icon name="copy" size="14" /> Copy</button>
          <a class="btn" :href="link.short_url" target="_blank" rel="noopener"><Icon name="external" size="14" /> Open</a>
        </template>
        <button v-if="!isWifi || !link.active" class="btn" @click="toggleActive"><Icon :name="link.active ? 'pause' : 'play'" size="14" /> {{ link.active ? 'Pause' : 'Activate' }}</button>
        <button v-if="!isQr" class="btn" @click="convertToQr"><Icon name="qr" size="14" /> Make QR code</button>
        <button class="btn danger" @click="deleting = true"><Icon name="trash" size="14" /> Delete</button>
      </div>
    </section>

    <form class="stack" @submit.prevent="save">
      <section class="card stack">
        <div class="row">
          <div class="grow">
            <h2>Opens</h2>
            <p class="muted small sub">{{ destinationHint }}</p>
          </div>
          <span v-if="!isWifi" class="muted small">{{ link.clicks }} total {{ isQr ? 'scans' : 'clicks' }}</span>
        </div>
        <TypePicker :model-value="form.type" :kind="link.kind" @update:model-value="pickType" />

        <label v-if="form.type === 'url'" class="field">
          Destination URL
          <input v-model="form.target_url" type="text" inputmode="url" autocapitalize="off" autocorrect="off" spellcheck="false" placeholder="https://example.com/your/long/url" />
        </label>
        <div v-else-if="form.type === 'file'" class="field">
          File
          <FileDrop v-model="form.file" @error="(m) => (error = m)" />
          <span class="muted small hint-line">
            Visitors see this file at the short link. Upload a new version anytime{{ isQr ? ' and printed codes show it right away' : '' }}.
          </span>
        </div>
        <PageEditor v-else-if="form.type === 'page'" v-model="form.content" :link-id="link.id" />
        <ContentFields v-else v-model="form.content" :type="form.type" />

        <p v-if="link.file && form.type !== 'file'" class="warn">Saving removes the uploaded file “{{ link.file.name }}”.</p>
        <p v-else-if="link.file && form.file && form.file.id !== link.file.id" class="warn">Saving replaces “{{ link.file.name }}” with “{{ form.file.name }}”.</p>
        <p v-if="form.type === 'wifi' && link.type !== 'wifi'" class="warn">Wi-Fi codes are static: the code holds the network details, so scans aren't counted and printed codes can't be changed.</p>
      </section>

      <section class="card stack">
        <h2>Details</h2>
        <div class="two">
          <label v-if="!isWifi" class="field">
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
      </section>

      <section v-if="!isWifi" class="card stack">
        <div>
          <h2>Access</h2>
          <p class="muted small sub">
            Limit who can open the link and for how long.
            <template v-if="staticCode"> These only apply when the code contains the short link.</template>
          </p>
        </div>
        <div class="two">
          <div class="field">
            <span><Icon name="clock" size="13" /> Expires <span class="hint">(optional)</span></span>
            <div class="row tight nowrap">
              <input v-model="form.expires" type="datetime-local" aria-label="Expiry date and time" />
              <button v-if="form.expires" type="button" class="btn sm ghost" @click="form.expires = ''">Clear</button>
            </div>
            <span class="muted small">{{ link.expired ? 'Expired: visitors see an “expired” page.' : 'After this, visitors see an “expired” page.' }}</span>
          </div>
          <div class="field">
            <span><Icon name="lock" size="13" /> Password <span class="hint">(optional)</span></span>
            <template v-if="link.has_password && !form.showPassword && !form.removePassword">
              <div class="row tight">
                <span class="badge on">Password set</span>
                <button type="button" class="btn sm" @click="form.showPassword = true">Change</button>
                <button type="button" class="btn sm ghost danger" @click="form.removePassword = true">Remove</button>
              </div>
            </template>
            <div v-else-if="form.removePassword" class="row tight">
              <span class="warn">Password will be removed.</span>
              <button type="button" class="btn sm ghost" @click="form.removePassword = false">Undo</button>
            </div>
            <input v-else v-model="form.password" type="text" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="128" :placeholder="link.has_password ? 'New password' : 'Visitors must enter this'" />
            <span class="muted small">Visitors enter it once per device, then it's remembered for 12 hours.</span>
          </div>
        </div>
      </section>

      <p v-if="error" class="error">{{ error }}</p>
      <div class="row save-bar" :class="{ show: dirty }">
        <button class="btn primary" :disabled="saving || !dirty">{{ saving ? 'Saving…' : 'Save changes' }}</button>
        <button v-if="dirty" type="button" class="btn ghost" @click="fillForm(link)">Discard</button>
      </div>
    </form>

    <div v-if="isQr" class="segmented tabs">
      <button :class="{ on: tab === 'design' }" @click="tab = 'design'"><Icon name="palette" size="14" /> Design</button>
      <button v-if="!isWifi" :class="{ on: tab === 'stats' }" @click="tab = 'stats'"><Icon name="chart" size="14" /> Analytics</button>
    </div>
    <h2 v-else class="section-title">Analytics</h2>

    <QrDesigner v-if="isQr && (tab === 'design' || isWifi)" :key="link.type" :link="link" @saved="(l) => (link = l)" />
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
.nowrap { flex-wrap: nowrap; }
.actions { gap: 8px; }
.sub { margin: 2px 0 0; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.tabs { justify-self: start; }
div.field { display: grid; gap: 6px; font-size: 0.8125rem; font-weight: 500; align-content: start; }
div.field > span:first-child { display: inline-flex; align-items: center; gap: 6px; }
div.field .hint { font-weight: 400; color: var(--muted); }
div.field .small { font-weight: 400; }
.hint-line { font-weight: 400; }
.section-title { margin-top: 4px; }
.save-bar { position: sticky; bottom: 12px; z-index: 5; }
.save-bar.show {
  padding: 10px; margin: 0 -10px; border-radius: var(--pill);
  background: color-mix(in srgb, var(--bg) 85%, transparent); backdrop-filter: blur(8px);
}
@media (max-width: 640px) { .two { grid-template-columns: 1fr; } }
</style>
