<script setup>
import { onBeforeUnmount, onMounted } from 'vue'
import Icon from './Icon.vue'

defineProps({
  title: { type: String, default: '' },
  width: { type: String, default: '440px' },
})
const emit = defineEmits(['close'])

function onKey(e) {
  if (e.key === 'Escape') emit('close')
}
onMounted(() => document.addEventListener('keydown', onKey))
onBeforeUnmount(() => document.removeEventListener('keydown', onKey))
</script>

<template>
  <Teleport to="body">
    <div class="backdrop" @pointerdown.self="emit('close')">
      <div class="dialog" role="dialog" aria-modal="true" :style="{ width }">
        <header class="row">
          <h2 class="grow truncate">{{ title }}</h2>
          <button class="btn ghost icon" aria-label="Close" @click="emit('close')"><Icon name="x" /></button>
        </header>
        <div class="body"><slot /></div>
        <footer v-if="$slots.footer" class="row"><slot name="footer" /></footer>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.backdrop {
  position: fixed; inset: 0; z-index: 60;
  display: grid; place-items: center; padding: 16px;
  background: rgba(0, 0, 0, 0.55); backdrop-filter: blur(2px);
  animation: fade 0.15s ease-out;
}
.dialog {
  max-width: calc(100vw - 32px); min-width: 0; max-height: calc(100vh - 32px); max-height: calc(100dvh - 32px); overflow: auto;
  -webkit-overflow-scrolling: touch;
  background: var(--card); border: 1px solid var(--border); border-radius: 14px;
  box-shadow: var(--shadow-lg); animation: rise 0.18s ease-out;
}
header { padding: 14px 14px 0 20px; flex-wrap: nowrap; }
.body { padding: 16px 20px 20px; }
footer { padding: 14px 20px; border-top: 1px solid var(--border); justify-content: flex-end; gap: 8px; }
@keyframes fade { from { opacity: 0; } }
@keyframes rise { from { transform: translateY(8px) scale(0.98); opacity: 0; } }
</style>
