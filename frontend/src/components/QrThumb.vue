<script setup>
import { ref, watch } from 'vue'
import { api } from '../api'

// Renders a link's saved QR design. Fetched as a blob because the API needs the auth header.
const props = defineProps({
  link: { type: Object, required: true },
  size: { type: Number, default: 256 },
})
import { thumbCache } from './thumbCache'

const url = ref('')

function cacheKey() {
  const l = props.link
  return `${l.id}|${l.updated_at}|${l.short_url}|${props.size}`
}

async function load() {
  const key = cacheKey()
  const cached = thumbCache.get(key, `${props.link.id}|${props.size}`)
  if (cached) {
    url.value = cached
    return
  }
  try {
    const blob = await api(`links/${props.link.id}/qr.png?size=${props.size}`, { blob: true })
    if (key === cacheKey()) url.value = thumbCache.set(key, `${props.link.id}|${props.size}`, blob)
  } catch {
    url.value = ''
  }
}
watch(cacheKey, load, { immediate: true })
</script>

<template>
  <div class="thumb">
    <img v-if="url" :src="url" :alt="`QR code for ${link.short_url}`" />
    <div v-else class="ph" />
  </div>
</template>

<style scoped>
.thumb { aspect-ratio: 1; border-radius: 8px; overflow: hidden; background: #fff; }
.thumb img { width: 100%; height: 100%; display: block; }
.ph { width: 100%; height: 100%; background: var(--soft); animation: pulse 1.2s ease-in-out infinite alternate; }
@keyframes pulse { to { opacity: 0.5; } }
</style>
