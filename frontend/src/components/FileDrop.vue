<script setup>
import { ref } from 'vue'
import { api } from '../api'
import { formatSize } from '../useLinkList'
import Icon from './Icon.vue'

// v-model is the uploaded file ({ id, name, mime, size }) or null.
const model = defineModel({ type: Object, default: null })
const emit = defineEmits(['error'])
const uploading = ref(false)
const dragging = ref(false)
const input = ref(null)

async function upload(file) {
  if (!file) return
  uploading.value = true
  emit('error', '')
  try {
    const fd = new FormData()
    fd.append('file', file)
    model.value = await api('files', { method: 'POST', body: fd })
  } catch (e) {
    emit('error', e.message)
  } finally {
    uploading.value = false
  }
}
function onPick(e) {
  const file = e.target.files?.[0]
  e.target.value = ''
  upload(file)
}
function onDrop(e) {
  dragging.value = false
  upload(e.dataTransfer?.files?.[0])
}
</script>

<template>
  <div
    class="file-drop"
    :class="{ dragging, has: model }"
    @dragover.prevent="dragging = true"
    @dragleave="dragging = false"
    @drop.prevent="onDrop"
  >
    <input ref="input" type="file" accept="application/pdf,image/png,image/jpeg,image/webp,image/gif" hidden @change="onPick" />
    <template v-if="model">
      <div class="icon-wrap"><Icon :name="model.mime === 'application/pdf' ? 'file' : 'image'" size="18" /></div>
      <div class="grow info">
        <div class="truncate name">{{ model.name }}</div>
        <div class="muted small">{{ model.mime === 'application/pdf' ? 'PDF' : 'Image' }} · {{ formatSize(model.size) }}</div>
      </div>
      <button type="button" class="btn sm" :disabled="uploading" @click="input.click()">
        <Icon name="upload" size="14" /> {{ uploading ? 'Uploading…' : 'Replace' }}
      </button>
    </template>
    <button v-else type="button" class="pick" :disabled="uploading" @click="input.click()">
      <Icon name="upload" size="18" />
      <strong>{{ uploading ? 'Uploading…' : 'Choose a file' }}</strong>
      <span class="muted small">PDF or image (PNG, JPG, WebP, GIF)</span>
    </button>
  </div>
</template>

<style scoped>
.file-drop {
  display: flex; align-items: center; gap: 12px; padding: 10px 12px; font-weight: 400;
  border: 1px dashed var(--border-strong); border-radius: var(--radius-sm); background: var(--soft);
}
.file-drop.has { border-style: solid; border-color: var(--border); }
.file-drop.dragging { border-color: var(--text); }
.icon-wrap {
  width: 36px; height: 36px; border-radius: 8px; display: grid; place-items: center; flex: none;
  background: var(--card); border: 1px solid var(--border);
}
.info { min-width: 0; }
.name { font-weight: 500; }
.pick {
  width: 100%; display: grid; justify-items: center; gap: 4px; padding: 14px 8px;
  border: 0; background: none; color: var(--text); font: inherit; cursor: pointer;
}
.pick:disabled { cursor: progress; opacity: 0.7; }
</style>
