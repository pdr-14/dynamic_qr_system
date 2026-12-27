<script setup>
import { ref } from 'vue'
import { api } from '../api'
import { toast } from '../toast'
import Modal from './Modal.vue'

const props = defineProps({ link: { type: Object, required: true } })
const emit = defineEmits(['close', 'deleted'])
const busy = ref(false)

async function confirmDelete() {
  busy.value = true
  try {
    await api(`links/${props.link.id}`, { method: 'DELETE' })
    toast(props.link.kind === 'qr' ? 'QR code deleted' : 'Short link deleted')
    emit('deleted', props.link)
  } catch (e) {
    toast(e.message, 'err')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Modal :title="link.kind === 'qr' ? 'Delete QR code?' : 'Delete short link?'" @close="emit('close')">
    <p class="text">
      <span class="mono">{{ link.short_url.replace(/^https?:\/\//, '') }}</span> and its analytics will be permanently deleted.
      <template v-if="link.kind === 'qr'"> Printed copies of this QR code will stop working.</template>
    </p>
    <template #footer>
      <button class="btn" @click="emit('close')">Cancel</button>
      <button class="btn danger-solid" :disabled="busy" @click="confirmDelete">{{ busy ? 'Deleting…' : 'Delete' }}</button>
    </template>
  </Modal>
</template>

<style scoped>
.text { margin: 0; color: var(--muted); }
.text .mono { color: var(--text); }
</style>
