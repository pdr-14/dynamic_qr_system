<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { api, downloadBlob } from '../api'
import { toast } from '../toast'
import FillPicker from './FillPicker.vue'
import { DIRECT_LABEL, encodedData } from '../linkTypes'

const props = defineProps({ link: { type: Object, required: true } })
const emit = defineEmits(['saved'])

const DEFAULTS = {
  module: 'square',
  eye_frame: 'square',
  eye_ball: 'square',
  fg: { type: 'solid', color1: '#0f172a', color2: '#6366f1', angle: 45 },
  eye: null,
  bg: '#ffffff',
  transparent: false,
  logo: null,
  logo_size: 0.22,
  margin: 2,
  ec: 'M',
  encode: 'short',
}

const PRESETS = [
  { name: 'Classic', style: {} },
  {
    name: 'Aurora',
    style: { module: 'rounded', eye_frame: 'rounded', eye_ball: 'rounded', fg: { type: 'linear', color1: '#4f46e5', color2: '#ec4899', angle: 45 } },
  },
  {
    name: 'Ocean',
    style: { module: 'dots', eye_frame: 'circle', eye_ball: 'circle', fg: { type: 'radial', color1: '#0ea5e9', color2: '#1e3a8a', angle: 0 } },
  },
  {
    name: 'Sunset',
    style: { module: 'rounded', eye_frame: 'rounded', eye_ball: 'circle', fg: { type: 'linear', color1: '#f97316', color2: '#db2777', angle: 90 }, eye: { type: 'solid', color1: '#9a3412', color2: '#9a3412', angle: 0 } },
  },
  {
    name: 'Forest',
    style: { module: 'dots', eye_frame: 'rounded', eye_ball: 'rounded', fg: { type: 'solid', color1: '#065f46', color2: '#065f46', angle: 0 }, bg: '#ecfdf5' },
  },
  {
    name: 'Neon',
    style: { module: 'rounded', eye_frame: 'circle', eye_ball: 'circle', fg: { type: 'linear', color1: '#22d3ee', color2: '#a3e635', angle: 135 }, bg: '#0b1020' },
  },
]

function clone(v) {
  return JSON.parse(JSON.stringify(v))
}

function merged(style) {
  const s = { ...clone(DEFAULTS), ...clone(style || {}) }
  s.fg = { ...DEFAULTS.fg, ...(s.fg || {}) }
  return s
}

const style = reactive(merged(props.link.qr_style))
const previewUrl = ref('')
const rendering = ref(false)
const renderError = ref('')
const saving = ref(false)
const uploading = ref(false)
const downloadSize = ref(1024)
const savedJson = ref(JSON.stringify(merged(props.link.qr_style)))

const dirty = computed(() => JSON.stringify(style) !== savedJson.value)
const customEye = computed({
  get: () => !!style.eye,
  set: (on) => { style.eye = on ? { type: 'solid', color1: '#f97316', color2: '#f97316', angle: 0 } : null },
})

// ---- contrast check (dark modules need to be darker than the background) ----
function luminance(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
const scanWarning = computed(() => {
  if (style.transparent) return 'Transparent background: make sure it is printed on a light surface.'
  const bg = luminance(style.bg)
  const colors = [style.fg.color1, ...(style.fg.type !== 'solid' ? [style.fg.color2] : [])]
  const fgL = Math.max(...colors.map(luminance))
  if (fgL > bg) return 'Inverted colors (light code on dark background). Many scanners cannot read this.'
  const ratio = (bg + 0.05) / (fgL + 0.05)
  if (ratio < 3) return `Low contrast (${ratio.toFixed(1)}:1). Use darker code colors or a lighter background.`
  return ''
})

// What the code contains: the short link (dynamic, default) or the content itself (static).
// Files and link pages always use the short link; Wi-Fi always holds the network details.
const qrData = computed(() => encodedData(props.link, style.encode))
const directLabel = computed(() => DIRECT_LABEL[props.link.type])

// ---- live preview (debounced) ----
let timer
let seq = 0
async function render() {
  const mySeq = ++seq
  rendering.value = true
  try {
    const blob = await api('qr/render', {
      method: 'POST',
      body: { data: qrData.value, style: clone(style), format: 'png', size: 560 },
      blob: true,
    })
    if (mySeq !== seq) return
    if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
    previewUrl.value = URL.createObjectURL(blob)
    renderError.value = ''
  } catch (e) {
    if (mySeq === seq) renderError.value = e.message
  } finally {
    if (mySeq === seq) rendering.value = false
  }
}
watch(style, () => {
  clearTimeout(timer)
  timer = setTimeout(render, 220)
}, { deep: true })
watch(qrData, render)
render()
onBeforeUnmount(() => previewUrl.value && URL.revokeObjectURL(previewUrl.value))

function applyPreset(p) {
  const logo = style.logo
  const logoSize = style.logo_size
  const encode = style.encode
  Object.assign(style, merged(p.style), { logo, logo_size: logoSize, encode })
}

async function onLogo(e) {
  const file = e.target.files?.[0]
  e.target.value = ''
  if (!file) return
  uploading.value = true
  try {
    const fd = new FormData()
    fd.append('file', file)
    const { id } = await api('uploads', { method: 'POST', body: fd })
    style.logo = id
  } catch (err) {
    toast(err.message, 'err')
  } finally {
    uploading.value = false
  }
}

async function save() {
  saving.value = true
  try {
    const updated = await api(`links/${props.link.id}`, { method: 'PATCH', body: { qr_style: clone(style) } })
    savedJson.value = JSON.stringify(merged(updated.qr_style))
    Object.assign(style, merged(updated.qr_style))
    emit('saved', updated)
    toast('QR design saved')
  } catch (e) {
    toast(e.message, 'err')
  } finally {
    saving.value = false
  }
}

async function download(format) {
  try {
    const blob = await api('qr/render', {
      method: 'POST',
      body: { data: qrData.value, style: clone(style), format, size: downloadSize.value },
      blob: true,
    })
    downloadBlob(blob, `qr-${props.link.slug}.${format}`)
  } catch (e) {
    toast(e.message, 'err')
  }
}

function presetSwatch(p) {
  const s = merged(p.style)
  const fg = s.fg.type === 'solid' ? s.fg.color1 : `linear-gradient(135deg, ${s.fg.color1}, ${s.fg.color2})`
  return { background: fg, outline: `3px solid ${s.bg}` }
}
</script>

<template>
  <div class="designer">
    <section class="card stack controls">
      <div v-if="directLabel" class="stack tight">
        <h3>QR content</h3>
        <div class="segmented wrap">
          <button type="button" :class="{ on: style.encode === 'short' }" @click="style.encode = 'short'">Short link</button>
          <button type="button" :class="{ on: style.encode === 'direct' }" @click="style.encode = 'direct'">{{ directLabel }}</button>
        </div>
        <p class="muted small hint">
          <template v-if="style.encode === 'short'">
            <strong>Recommended.</strong> The code contains your short link, so you can change what it opens after printing and see scan stats.
          </template>
          <template v-else>
            The code contains the {{ directLabel.toLowerCase() }} itself. Scans never reach this server, but printed codes <strong>cannot be edited</strong> later and scans are <strong>not tracked</strong>.
          </template>
        </p>
      </div>
      <p v-else-if="link.type === 'wifi'" class="muted small hint">
        Wi-Fi codes contain the network name and password, so phones can join straight from the camera.
        If you print it publicly, use a separate guest network.
      </p>

      <div>
        <h3>Presets</h3>
        <div class="presets">
          <button v-for="p in PRESETS" :key="p.name" type="button" class="preset" @click="applyPreset(p)">
            <span class="swatch" :style="presetSwatch(p)" />
            {{ p.name }}
          </button>
        </div>
      </div>

      <div class="grid2">
        <div class="stack tight">
          <h3>Body shape</h3>
          <div class="segmented">
            <button v-for="m in ['square', 'rounded', 'dots']" :key="m" type="button" :class="{ on: style.module === m }" @click="style.module = m">{{ m }}</button>
          </div>
        </div>
        <div class="stack tight">
          <h3>Eye frame</h3>
          <div class="segmented">
            <button v-for="m in ['square', 'rounded', 'circle']" :key="m" type="button" :class="{ on: style.eye_frame === m }" @click="style.eye_frame = m">{{ m }}</button>
          </div>
        </div>
        <div class="stack tight">
          <h3>Eye ball</h3>
          <div class="segmented">
            <button v-for="m in ['square', 'rounded', 'circle']" :key="m" type="button" :class="{ on: style.eye_ball === m }" @click="style.eye_ball = m">{{ m }}</button>
          </div>
        </div>
      </div>

      <div class="stack tight">
        <h3>Code color</h3>
        <FillPicker v-model="style.fg" />
      </div>

      <div class="stack tight">
        <label class="row check"><input v-model="customEye" type="checkbox" /> <h3>Custom eye color</h3></label>
        <FillPicker v-if="style.eye" v-model="style.eye" />
      </div>

      <div class="stack tight">
        <h3>Background</h3>
        <div class="row">
          <input v-model="style.bg" type="color" :disabled="style.transparent" />
          <span class="mono small muted">{{ style.bg }}</span>
          <label class="row check small"><input v-model="style.transparent" type="checkbox" /> Transparent</label>
        </div>
      </div>

      <div class="stack tight">
        <h3>Logo</h3>
        <div class="row">
          <img v-if="style.logo" :src="`api/uploads/${style.logo}`" alt="Logo" class="logo-thumb" />
          <label class="btn sm">
            {{ uploading ? 'Uploading…' : style.logo ? 'Replace logo' : 'Upload logo' }}
            <input type="file" accept="image/png,image/jpeg,image/webp,image/gif" hidden @change="onLogo" />
          </label>
          <button v-if="style.logo" type="button" class="btn sm ghost" @click="style.logo = null">Remove</button>
        </div>
        <label v-if="style.logo" class="field">
          Logo size · {{ Math.round(style.logo_size * 100) }}%
          <input v-model.number="style.logo_size" type="range" min="0.1" max="0.3" step="0.01" />
        </label>
      </div>

      <details class="advanced">
        <summary><h3>Advanced</h3></summary>
        <div class="grid2 pad">
          <label class="field">
            Quiet zone · {{ style.margin }} modules
            <input v-model.number="style.margin" type="range" min="0" max="10" />
          </label>
          <label class="field">
            Error correction
            <select v-model="style.ec" :disabled="!!style.logo">
              <option value="L">Low (7%)</option>
              <option value="M">Medium (15%)</option>
              <option value="Q">Quartile (25%)</option>
              <option value="H">High (30%)</option>
            </select>
            <span v-if="style.logo" class="muted small">Locked to High while a logo is used.</span>
          </label>
        </div>
      </details>
    </section>

    <aside class="card preview-card">
      <div class="preview" :class="{ checker: style.transparent, busy: rendering }">
        <img v-if="previewUrl" :src="previewUrl" alt="QR code preview" />
      </div>
      <p v-if="renderError" class="error">{{ renderError }}</p>
      <p v-else-if="scanWarning" class="warn">⚠ {{ scanWarning }}</p>
      <p v-else class="muted small center encodes">Encodes <span class="mono">{{ qrData }}</span></p>

      <button class="btn primary full" :disabled="saving || !dirty" @click="save">
        {{ saving ? 'Saving…' : dirty ? 'Save design' : 'Design saved' }}
      </button>
      <div class="row dl">
        <select v-model.number="downloadSize" class="size">
          <option :value="512">512 px</option>
          <option :value="1024">1024 px</option>
          <option :value="2048">2048 px</option>
          <option :value="4096">4096 px</option>
        </select>
        <button class="btn grow" @click="download('png')">PNG</button>
        <button class="btn grow" @click="download('svg')">SVG</button>
      </div>
    </aside>
  </div>
</template>

<style scoped>
.designer { display: grid; grid-template-columns: minmax(0, 1fr) 380px; gap: 16px; align-items: start; }
.controls { gap: 22px; }
.tight { gap: 8px; }
.grid2 { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 16px; }
.presets { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
.preset {
  display: inline-flex; align-items: center; gap: 8px; padding: 6px 12px 6px 8px;
  border: 1px solid var(--border); border-radius: 99px; background: var(--card);
  color: var(--text); font: inherit; font-size: 0.85rem; font-weight: 600; cursor: pointer;
}
.preset:hover { border-color: var(--accent); }
.swatch { width: 18px; height: 18px; border-radius: 50%; outline-offset: -1px; box-shadow: 0 0 0 1px var(--border); }
.check { gap: 8px; cursor: pointer; }
.logo-thumb { width: 38px; height: 38px; object-fit: contain; border-radius: 8px; border: 1px solid var(--border); background: #fff; }
.advanced summary { cursor: pointer; list-style: none; }
.advanced summary::before { content: '▸ '; color: var(--muted); }
.advanced[open] summary::before { content: '▾ '; }
.advanced summary h3 { display: inline; }
.pad { margin-top: 12px; }

.preview-card { position: sticky; top: 80px; display: grid; gap: 12px; }
.preview {
  aspect-ratio: 1; border-radius: 12px; overflow: hidden; display: grid; place-items: center;
  background: var(--soft); transition: opacity 0.2s;
}
.preview img { width: 100%; height: 100%; display: block; }
.preview.busy { opacity: 0.75; }
.checker {
  background-color: #fff;
  background-image: linear-gradient(45deg, #e5e7eb 25%, transparent 25%), linear-gradient(-45deg, #e5e7eb 25%, transparent 25%),
    linear-gradient(45deg, transparent 75%, #e5e7eb 75%), linear-gradient(-45deg, transparent 75%, #e5e7eb 75%);
  background-size: 20px 20px;
  background-position: 0 0, 0 10px, 10px -10px, -10px 0;
}
.hint { margin: 0; max-width: 62ch; }
.hint strong { color: var(--text); font-weight: 500; }
.center { text-align: center; word-break: break-all; margin: 0; }
.encodes { white-space: pre-line; max-height: 7.5em; overflow: auto; }
.segmented.wrap { flex-wrap: wrap; align-self: start; justify-self: start; }
.full { width: 100%; }
.dl { flex-wrap: nowrap; gap: 8px; }
.size { width: auto; }
.warn, .error { margin: 0; }
@media (max-width: 900px) {
  .designer { grid-template-columns: 1fr; }
  .preview-card { position: static; order: -1; }
}
</style>
