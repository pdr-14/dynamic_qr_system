<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { api } from '../api'
import { CONTENT_TYPES, DIRECT_LABEL, STATIC_ONLY, defaultTitle, emptyContent, normalizeUrl } from '../linkTypes'
import Modal from './Modal.vue'
import FileDrop from './FileDrop.vue'
import TagInput from './TagInput.vue'
import TypePicker from './TypePicker.vue'
import ContentFields from './ContentFields.vue'

const props = defineProps({
  kind: { type: String, required: true }, // 'qr' | 'link'
  baseUrl: { type: String, required: true },
})
const emit = defineEmits(['close', 'created'])

const form = ref({ type: 'url', target_url: '', file: null, content: {}, slug: '', title: '', tags: [], encode: 'short' })
const busy = ref(false)
const error = ref('')
const knownTags = ref([])

// Each type keeps its own draft, so switching back and forth doesn't lose typing.
const drafts = {}
watch(() => form.value.type, (type, old) => {
  if (old && CONTENT_TYPES.has(old)) drafts[old] = form.value.content
  form.value.content = drafts[type] || emptyContent(type)
  error.value = ''
}, { immediate: true })

onMounted(async () => {
  try {
    knownTags.value = (await api('tags')).map((t) => t.tag)
  } catch { /* suggestions are optional */ }
})

const type = computed(() => form.value.type)
const isStaticType = computed(() => STATIC_ONLY.has(type.value))
const hasEncodeChoice = computed(() => props.kind === 'qr' && type.value in DIRECT_LABEL)
const usesShortLink = computed(() => !isStaticType.value && !(hasEncodeChoice.value && form.value.encode === 'direct'))

const intro = computed(() => {
  if (type.value === 'page') return 'A simple mobile page with your picture, a short bio and buttons. Ideal for a table QR code or an Instagram bio.'
  if (type.value === 'wifi') return 'Guests scan it and join your network. Wi-Fi codes are static: reprint if the password changes.'
  if (type.value === 'vcard') return 'Visitors save your details straight to their contacts.'
  if (props.kind === 'qr') return 'Choose what the code opens. You can change it later, even after printing.'
  return 'A short, memorable link. You can change where it goes anytime.'
})

async function submit() {
  error.value = ''
  if (busy.value) return
  const f = form.value
  if (f.type === 'file' && !f.file) return (error.value = 'Choose a file to upload')
  if (f.type === 'url' && !f.target_url.trim()) return (error.value = 'Enter the destination URL')
  busy.value = true
  try {
    const body = { kind: props.kind, type: f.type, title: f.title, tags: f.tags }
    if (f.type === 'file') body.file_id = f.file.id
    else if (f.type === 'url') body.target_url = normalizeUrl(f.target_url)
    else body.content = f.content
    if (!body.title.trim()) body.title = defaultTitle(f.type, f.content).slice(0, 200)
    if (f.slug.trim() && usesShortLink.value) body.slug = f.slug.trim()
    if (hasEncodeChoice.value && f.encode === 'direct') body.qr_style = { encode: 'direct' }
    emit('created', await api('links', { method: 'POST', body }))
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Modal :title="kind === 'qr' ? 'New QR code' : 'New short link'" width="520px" @close="emit('close')">
    <form id="create-form" class="stack" novalidate @submit.prevent="submit">
      <div class="field">
        Opens
        <TypePicker v-model="form.type" :kind="kind" />
        <span class="muted small">{{ intro }}</span>
      </div>

      <label v-if="type === 'url'" class="field">
        Destination URL
        <input v-model="form.target_url" type="text" inputmode="url" autocapitalize="off" autocorrect="off" spellcheck="false" placeholder="https://example.com/your/long/url" />
      </label>
      <div v-else-if="type === 'file'" class="field">
        File
        <FileDrop v-model="form.file" @error="(m) => (error = m)" />
        <span class="muted small">Great for menus and flyers. Replace the file later and every printed code shows the new one.</span>
      </div>
      <template v-else-if="type === 'page'">
        <label class="field">
          Heading
          <input v-model="form.content.title" type="text" maxlength="80" placeholder="Cafe Luna" />
        </label>
        <label class="field">
          <span>Short bio <span class="hint">(optional)</span></span>
          <textarea v-model="form.content.bio" rows="2" maxlength="300" />
        </label>
        <p class="muted small note">Add your picture and buttons on the next screen.</p>
      </template>
      <ContentFields v-else v-model="form.content" :type="type" />

      <div v-if="hasEncodeChoice" class="field">
        QR content
        <div class="segmented" role="radiogroup" aria-label="QR content">
          <button type="button" role="radio" :aria-checked="form.encode === 'short'" :class="{ on: form.encode === 'short' }" @click="form.encode = 'short'">Short link (default)</button>
          <button type="button" role="radio" :aria-checked="form.encode === 'direct'" :class="{ on: form.encode === 'direct' }" @click="form.encode = 'direct'">{{ DIRECT_LABEL[type] }}</button>
        </div>
        <span class="muted small">
          <template v-if="form.encode === 'short'">Editable after printing and scans are counted. The code shows your short link address.</template>
          <template v-else>The code holds the {{ DIRECT_LABEL[type].toLowerCase() }} itself. Scans never touch this server, but it can't be edited after printing and isn't tracked.</template>
        </span>
      </div>

      <label class="field">
        <span>Title <span class="hint">(optional, only you see it)</span></span>
        <input v-model="form.title" type="text" placeholder="e.g. Table QR, front window" maxlength="200" />
      </label>
      <div class="field">
        <span>Tags <span class="hint">(optional)</span></span>
        <TagInput v-model="form.tags" :suggestions="knownTags" />
      </div>
      <label v-if="usesShortLink" class="field">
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
        {{ busy ? 'Creating…' : kind === 'qr' ? 'Create & design' : type === 'page' ? 'Create & add buttons' : 'Create link' }}
      </button>
    </template>
  </Modal>
</template>

<style scoped>
.note { margin: -6px 0 0; }
div.field { display: grid; gap: 6px; font-size: 0.8125rem; font-weight: 500; }
div.field .small { font-weight: 400; }
div.field .hint { font-weight: 400; color: var(--muted); }
div.field .segmented { justify-self: start; flex-wrap: wrap; }
</style>
