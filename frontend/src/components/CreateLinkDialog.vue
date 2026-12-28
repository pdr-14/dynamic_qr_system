<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api'
import Modal from './Modal.vue'
import FileDrop from './FileDrop.vue'
import TagInput from './TagInput.vue'

const props = defineProps({
  kind: { type: String, required: true }, // 'qr' | 'link'
  baseUrl: { type: String, required: true },
})
const emit = defineEmits(['close', 'created'])

const form = ref({ source: 'url', target_url: '', file: null, slug: '', title: '', tags: [], encode: 'short' })
const busy = ref(false)
const error = ref('')
const knownTags = ref([])

onMounted(async () => {
  try {
    knownTags.value = (await api('tags')).map((t) => t.tag)
  } catch { /* suggestions are optional */ }
})

/** Phone keyboards often omit the scheme; accept "example.com" and add https://. */
function normalizeUrl(raw) {
  const v = raw.trim()
  return /^[a-z][a-z0-9+.-]*:\/\//i.test(v) ? v : `https://${v}`
}

async function submit() {
  error.value = ''
  if (busy.value) return
  const isFile = form.value.source === 'file'
  if (isFile && !form.value.file) {
    error.value = 'Choose a file to upload'
    return
  }
  if (!isFile && !form.value.target_url.trim()) {
    error.value = 'Enter the destination URL'
    return
  }
  busy.value = true
  try {
    const body = { kind: props.kind, title: form.value.title, tags: form.value.tags }
    if (isFile) body.file_id = form.value.file.id
    else body.target_url = normalizeUrl(form.value.target_url)
    if (form.value.slug.trim() && (isFile || props.kind !== 'qr' || form.value.encode === 'short')) {
      body.slug = form.value.slug.trim()
    }
    if (!isFile && props.kind === 'qr' && form.value.encode === 'direct') body.qr_style = { encode: 'direct' }
    emit('created', await api('links', { method: 'POST', body }))
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Modal :title="kind === 'qr' ? 'New QR code' : 'New short link'" width="480px" @close="emit('close')">
    <form id="create-form" class="stack" novalidate @submit.prevent="submit">
      <p class="muted small intro">
        <template v-if="kind === 'qr'">Choose what the code contains. You can switch this later in the designer.</template>
        <template v-else>Create a short, memorable URL. You can change the destination anytime.</template>
      </p>
      <div class="field">
        Opens
        <div class="segmented" role="radiogroup" aria-label="Destination type">
          <button type="button" role="radio" :aria-checked="form.source === 'url'" :class="{ on: form.source === 'url' }" @click="form.source = 'url'">Website link</button>
          <button type="button" role="radio" :aria-checked="form.source === 'file'" :class="{ on: form.source === 'file' }" @click="form.source = 'file'">File (PDF / image)</button>
        </div>
      </div>
      <label v-if="form.source === 'url'" class="field">
        Destination URL
        <input v-model="form.target_url" type="text" inputmode="url" autocapitalize="off" autocorrect="off" spellcheck="false" placeholder="https://example.com/your/long/url" />
      </label>
      <div v-else class="field">
        File
        <FileDrop v-model="form.file" @error="(m) => (error = m)" />
        <span class="muted small">Great for menus and flyers. Replace the file later and every printed code shows the new one.</span>
      </div>
      <div v-if="kind === 'qr' && form.source === 'url'" class="field">
        QR content
        <div class="segmented" role="radiogroup" aria-label="QR content">
          <button type="button" role="radio" :aria-checked="form.encode === 'short'" :class="{ on: form.encode === 'short' }" @click="form.encode = 'short'">Short link (default)</button>
          <button type="button" role="radio" :aria-checked="form.encode === 'direct'" :class="{ on: form.encode === 'direct' }" @click="form.encode = 'direct'">Destination URL</button>
        </div>
        <span class="muted small">
          <template v-if="form.encode === 'short'">Editable after printing and scans are counted. The code shows your short link address.</template>
          <template v-else>The code holds the destination itself. Scans never touch this server, but it can't be edited after printing and isn't tracked.</template>
        </span>
      </div>
      <label class="field">
        <span>Title <span class="hint">(optional)</span></span>
        <input v-model="form.title" type="text" placeholder="e.g. Restaurant menu" maxlength="200" />
      </label>
      <div class="field">
        <span>Tags <span class="hint">(optional)</span></span>
        <TagInput v-model="form.tags" :suggestions="knownTags" />
      </div>
      <label v-if="kind !== 'qr' || form.source === 'file' || form.encode === 'short'" class="field">
        <span>Custom slug <span class="hint">(optional)</span></span>
        <div class="input-prefix">
          <span>{{ baseUrl.replace(/^https?:\/\//, '') }}/</span>
          <input v-model="form.slug" type="text" autocapitalize="off" autocorrect="off" spellcheck="false" placeholder="auto-generated" maxlength="64" />
        </div>
      </label>
      <p v-if="error" class="error">{{ error }}</p>
      <button type="submit" hidden tabindex="-1" aria-hidden="true"></button>
    </form>
    <template #footer>
      <button class="btn" type="button" @click="emit('close')">Cancel</button>
      <button class="btn primary" type="button" :disabled="busy" @click="submit">
        {{ busy ? 'Creating…' : kind === 'qr' ? 'Create & design' : 'Create link' }}
      </button>
    </template>
  </Modal>
</template>

<style scoped>
.intro { margin: 0; }
div.field { display: grid; gap: 6px; font-size: 0.8125rem; font-weight: 500; }
div.field .small { font-weight: 400; }
div.field .hint { font-weight: 400; color: var(--muted); }
div.field .segmented { justify-self: start; }
</style>
