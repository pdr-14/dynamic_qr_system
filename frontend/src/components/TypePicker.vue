<script setup>
import { computed } from 'vue'
import { TYPES } from '../linkTypes'
import Icon from './Icon.vue'

const props = defineProps({ kind: { type: String, default: 'qr' } })
const model = defineModel({ type: String, required: true })
const options = computed(() => TYPES.filter((t) => props.kind === 'qr' || !t.qrOnly))
</script>

<template>
  <div class="type-picker" role="radiogroup" aria-label="What it opens">
    <button
      v-for="t in options" :key="t.value" type="button" role="radio"
      class="type-opt" :class="{ on: model === t.value }" :aria-checked="model === t.value"
      @click="model = t.value"
    >
      <Icon :name="t.icon" size="16" />
      <span>{{ t.label }}</span>
    </button>
  </div>
</template>

<style scoped>
.type-picker { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; }
.type-opt {
  display: grid; justify-items: center; gap: 4px; padding: 10px 4px; border-radius: 12px; cursor: pointer;
  border: 1px solid var(--border); background: var(--card); color: var(--muted);
  font: inherit; font-size: 0.75rem; font-weight: 500;
}
.type-opt span { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
.type-opt:hover { color: var(--text); border-color: var(--border-strong); }
.type-opt:focus-visible { outline: none; box-shadow: 0 0 0 3px var(--ring); }
.type-opt.on { color: var(--text); border-color: var(--text); box-shadow: 0 0 0 1px var(--text); }
</style>
