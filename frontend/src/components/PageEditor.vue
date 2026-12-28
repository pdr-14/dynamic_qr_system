<script setup>
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'
import { toast } from '../toast'
import Icon from './Icon.vue'
import { destinationLabel } from '../linkTypes'

// Editor for a link page (link-in-bio). v-model is the page content.
const props = defineProps({ linkId: { type: Number, default: null } })
const page = defineModel({ type: Object, required: true })

const myLinks = ref([])
const uploading = ref(false)

onMounted(async () => {
  try {
    myLinks.value = (await api('links')).filter((l) => l.id !== props.linkId && l.type !== 'wifi' && l.type !== 'page')
  } catch { /* the picker is optional */ }
})
const linkName = (l) => l.title || (l.type === 'url' ? `${l.slug} → ${destinationLabel(l)}` : destinationLabel(l))

const customColor = computed({
  get: () => !!page.value.button_color,
  set: (on) => { page.value.button_color = on ? '#18181b' : '' },
})

function addItem() {
  page.value.items.push({ label: '', url: '', link_id: null })
}
function move(i, d) {
  const items = page.value.items
  const j = i + d
  if (j < 0 || j >= items.length) return
  ;[items[i], items[j]] = [items[j], items[i]]
}
function setTarget(item, value) {
  if (value === 'url') {
    item.link_id = null
  } else {
    item.link_id = Number(value)
    item.url = ''
    const l = myLinks.value.find((x) => x.id === item.link_id)
    if (l && !item.label) item.label = l.title || destinationLabel(l)
  }
}

async function onAvatar(e) {
  const file = e.target.files?.[0]
  e.target.value = ''
  if (!file) return
  uploading.value = true
  try {
    const fd = new FormData()
    fd.append('file', file)
    page.value.avatar = (await api('uploads', { method: 'POST', body: fd })).id
  } catch (err) {
    toast(err.message, 'err')
  } finally {
    uploading.value = false
  }
}
</script>

<template>
  <div class="page-editor">
    <div class="head-row">
      <div class="avatar">
        <img v-if="page.avatar" :src="`api/uploads/${page.avatar}`" alt="" />
        <Icon v-else name="image" size="18" />
      </div>
      <div class="row tight">
        <label class="btn sm">
          {{ uploading ? 'Uploading…' : page.avatar ? 'Replace picture' : 'Add picture' }}
          <input type="file" accept="image/png,image/jpeg,image/webp,image/gif" hidden @change="onAvatar" />
        </label>
        <button v-if="page.avatar" type="button" class="btn sm ghost" @click="page.avatar = null">Remove</button>
      </div>
    </div>

    <label class="field">
      Heading
      <input v-model="page.title" type="text" maxlength="80" placeholder="Cafe Luna" />
    </label>
    <label class="field">
      <span>Short bio <span class="hint">(optional)</span></span>
      <textarea v-model="page.bio" rows="2" maxlength="300" placeholder="Fresh coffee and brunch, open daily 8–4" />
    </label>

    <div class="two">
      <div class="field">
        Theme
        <div class="segmented">
          <button type="button" :class="{ on: page.theme === 'dark' }" @click="page.theme = 'dark'">Dark</button>
          <button type="button" :class="{ on: page.theme === 'light' }" @click="page.theme = 'light'">Light</button>
        </div>
      </div>
      <div class="field">
        Button color
        <div class="row tight">
          <label class="row check small"><input v-model="customColor" type="checkbox" /> Custom</label>
          <input v-if="customColor" v-model="page.button_color" type="color" />
        </div>
      </div>
    </div>

    <div class="field">
      <span>Buttons <span class="hint">· {{ page.items.length }}</span></span>
      <ol v-if="page.items.length" class="items">
        <li v-for="(item, i) in page.items" :key="i" class="item">
          <div class="order">
            <button type="button" class="btn ghost icon xs" :disabled="i === 0" aria-label="Move up" @click="move(i, -1)"><Icon name="up" size="14" /></button>
            <button type="button" class="btn ghost icon xs" :disabled="i === page.items.length - 1" aria-label="Move down" @click="move(i, 1)"><Icon name="down" size="14" /></button>
          </div>
          <div class="item-fields">
            <input v-model="item.label" type="text" maxlength="80" placeholder="Button label, e.g. Our menu" aria-label="Button label" />
            <div class="target">
              <select :value="item.link_id ?? 'url'" aria-label="Button opens" @change="setTarget(item, $event.target.value)">
                <option value="url">Web address</option>
                <optgroup v-if="myLinks.length" label="Your links and QR codes (clicks counted)">
                  <option v-for="l in myLinks" :key="l.id" :value="l.id">{{ linkName(l) }}</option>
                </optgroup>
              </select>
              <input
                v-if="item.link_id == null" v-model="item.url" type="text" inputmode="url" autocapitalize="off"
                spellcheck="false" placeholder="instagram.com/you" aria-label="Button address"
              />
            </div>
          </div>
          <button type="button" class="btn ghost icon danger" aria-label="Remove button" @click="page.items.splice(i, 1)"><Icon name="x" size="14" /></button>
        </li>
      </ol>
      <button type="button" class="btn sm add" @click="addItem"><Icon name="plus" size="14" /> Add button</button>
      <span class="muted small">Buttons can open any web address, phone (tel:), SMS (sms:) or email (mailto:), or one of your own links. Clicks on your own links are counted.</span>
    </div>
  </div>
</template>

<style scoped>
.page-editor { display: grid; gap: 14px; }
.head-row { display: flex; align-items: center; gap: 14px; }
.avatar {
  width: 56px; height: 56px; border-radius: 50%; overflow: hidden; flex: none; display: grid; place-items: center;
  background: var(--soft); border: 1px solid var(--border); color: var(--muted);
}
.avatar img { width: 100%; height: 100%; object-fit: cover; }
.tight { gap: 8px; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
div.field { display: grid; gap: 6px; font-size: 0.8125rem; font-weight: 500; }
div.field .hint { font-weight: 400; color: var(--muted); }
div.field .small { font-weight: 400; }
.segmented { justify-self: start; }
.check { gap: 8px; cursor: pointer; font-weight: 400; }
.items { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; }
.item {
  display: flex; align-items: center; gap: 8px; padding: 8px; border-radius: var(--radius-sm);
  border: 1px solid var(--border); background: var(--soft);
}
.order { display: grid; gap: 2px; }
.btn.xs { width: 24px; height: 22px; }
.item-fields { flex: 1; min-width: 0; display: grid; gap: 6px; }
.target { display: grid; grid-template-columns: minmax(120px, 200px) 1fr; gap: 6px; }
.target select:only-child { grid-column: 1 / -1; }
.add { justify-self: start; }
@media (max-width: 520px) {
  .two, .target { grid-template-columns: 1fr; }
}
</style>
