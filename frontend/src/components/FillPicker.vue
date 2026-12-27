<script setup>
const fill = defineModel({ type: Object, required: true })
defineProps({ allowGradient: { type: Boolean, default: true } })
</script>

<template>
  <div class="stack fill">
    <div v-if="allowGradient" class="segmented">
      <button v-for="t in ['solid', 'linear', 'radial']" :key="t" type="button" :class="{ on: fill.type === t }" @click="fill.type = t">
        {{ t }}
      </button>
    </div>
    <div class="row">
      <input v-model="fill.color1" type="color" :title="fill.type === 'solid' ? 'Color' : 'Start color'" />
      <template v-if="fill.type !== 'solid'">
        <span class="arrow">→</span>
        <input v-model="fill.color2" type="color" title="End color" />
      </template>
      <span class="mono small muted">{{ fill.color1 }}<template v-if="fill.type !== 'solid'"> → {{ fill.color2 }}</template></span>
    </div>
    <label v-if="fill.type === 'linear'" class="field">
      Angle · {{ fill.angle }}°
      <input v-model.number="fill.angle" type="range" min="0" max="360" step="5" />
    </label>
  </div>
</template>

<style scoped>
.fill { gap: 10px; }
.segmented { justify-self: start; }
.arrow { color: var(--muted); }
</style>
