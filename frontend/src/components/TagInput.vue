<script setup>
import { ref } from 'vue'
import Icon from './Icon.vue'

// v-model is an array of tag strings. Enter, comma or Tab adds; Backspace on empty removes.
const model = defineModel({ type: Array, default: () => [] })
defineProps({ suggestions: { type: Array, default: () => [] } })
const text = ref('')

function clean(v) {
  return v.replace(/[^\p{L}\p{N} _-]+/gu, '').replace(/\s+/g, ' ').trim().toLowerCase().slice(0, 32)
}
function add(raw = text.value) {
  const parts = raw.split(',').map(clean).filter(Boolean)
  const next = [...model.value]
  for (const t of parts) if (!next.includes(t) && next.length < 12) next.push(t)
  model.value = next
  text.value = ''
}
function remove(tag) {
  model.value = model.value.filter((t) => t !== tag)
}
function onKey(e) {
  if (e.key === 'Enter' || e.key === ',' || (e.key === 'Tab' && text.value.trim())) {
    e.preventDefault()
    add()
  } else if (e.key === 'Backspace' && !text.value && model.value.length) {
    model.value = model.value.slice(0, -1)
  }
}
function onInput() {
  if (text.value.includes(',')) add()
}
</script>

<template>
  <div class="tag-input">
    <div class="box">
      <span v-for="t in model" :key="t" class="tag">
        {{ t }}
        <button type="button" :aria-label="`Remove ${t}`" @click="remove(t)"><Icon name="x" size="11" /></button>
      </span>
      <input
        v-model="text"
        type="text"
        enterkeyhint="done"
        autocapitalize="off"
        autocorrect="off"
        spellcheck="false"
        :placeholder="model.length ? '' : 'e.g. menu, offers'"
        @keydown="onKey"
        @input="onInput"
        @blur="text.trim() && add()"
      />
    </div>
    <div v-if="suggestions.filter((s) => !model.includes(s)).length" class="suggest">
      <button
        v-for="s in suggestions.filter((s) => !model.includes(s)).slice(0, 8)"
        :key="s"
        type="button"
        class="chip"
        @click="add(s)"
      >+ {{ s }}</button>
    </div>
  </div>
</template>

<style scoped>
.tag-input { display: grid; gap: 6px; font-weight: 400; }
.box {
  display: flex; flex-wrap: wrap; align-items: center; gap: 6px;
  min-height: 38px; padding: 5px 8px; border: 1px solid var(--border); border-radius: var(--radius-sm);
  background: var(--input, var(--card));
}
.box:focus-within { border-color: var(--border-strong); box-shadow: 0 0 0 3px var(--ring); }
.box input { flex: 1; min-width: 90px; border: 0; padding: 0 4px; height: 26px; background: transparent; box-shadow: none; }
.box input:focus { box-shadow: none; }
.tag {
  display: inline-flex; align-items: center; gap: 4px; height: 24px; padding: 0 4px 0 10px;
  border-radius: 99px; background: var(--soft); border: 1px solid var(--border); font-size: 0.75rem;
}
.tag button {
  display: grid; place-items: center; width: 18px; height: 18px; padding: 0; border: 0; border-radius: 50%;
  background: transparent; color: var(--muted); cursor: pointer;
}
.tag button:hover { background: var(--hover); color: var(--text); }
.suggest { display: flex; flex-wrap: wrap; gap: 6px; }
</style>
