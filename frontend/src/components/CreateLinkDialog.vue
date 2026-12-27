<script setup>
import { ref } from 'vue'
import { api } from '../api'
import Modal from './Modal.vue'

const props = defineProps({
  kind: { type: String, required: true }, // 'qr' | 'link'
  baseUrl: { type: String, required: true },
})
const emit = defineEmits(['close', 'created'])

const form = ref({ target_url: '', slug: '', title: '' })
const busy = ref(false)
const error = ref('')

async function submit() {
  error.value = ''
  busy.value = true
  try {
    const body = { kind: props.kind, target_url: form.value.target_url.trim(), title: form.value.title }
    if (form.value.slug.trim()) body.slug = form.value.slug.trim()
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
    <form id="create-form" class="stack" @submit.prevent="submit">
      <p class="muted small intro">
        <template v-if="kind === 'qr'">The QR code encodes a short link. You can change the destination later without reprinting.</template>
        <template v-else>Create a short, memorable URL. You can change the destination anytime.</template>
      </p>
      <label class="field">
        Destination URL
        <input v-model="form.target_url" type="url" placeholder="https://example.com/your/long/url" required autofocus />
      </label>
      <label class="field">
        <span>Title <span class="hint">(optional)</span></span>
        <input v-model="form.title" type="text" placeholder="e.g. Restaurant menu" maxlength="200" />
      </label>
      <label class="field">
        <span>Custom slug <span class="hint">(optional)</span></span>
        <div class="input-prefix">
          <span>{{ baseUrl.replace(/^https?:\/\//, '') }}/</span>
          <input v-model="form.slug" type="text" placeholder="auto-generated" maxlength="64" />
        </div>
      </label>
      <p v-if="error" class="error">{{ error }}</p>
    </form>
    <template #footer>
      <button class="btn" type="button" @click="emit('close')">Cancel</button>
      <button class="btn primary" type="submit" form="create-form" :disabled="busy">
        {{ busy ? 'Creating…' : kind === 'qr' ? 'Create & design' : 'Create link' }}
      </button>
    </template>
  </Modal>
</template>

<style scoped>
.intro { margin: 0; }
</style>
