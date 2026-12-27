<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, copyText } from '../api'
import { toast } from '../toast'
import Icon from '../components/Icon.vue'
import QrDesigner from '../components/QrDesigner.vue'
import StatsPanel from '../components/StatsPanel.vue'
import ConfirmDeleteDialog from '../components/ConfirmDeleteDialog.vue'

const props = defineProps({ id: { type: String, required: true } })
const route = useRoute()
const router = useRouter()

const link = ref(null)
const form = ref({})
const saving = ref(false)
const error = ref('')
const tab = ref('design')
const deleting = ref(false)

const isQr = computed(() => link.value?.kind === 'qr')
const listRoute = computed(() => (isQr.value ? { name: 'qr' } : { name: 'links' }))
const dirty = computed(
  () => link.value && ['target_url', 'slug', 'title'].some((k) => form.value[k] !== link.value[k]),
)

function fillForm(l) {
  form.value = { target_url: l.target_url, slug: l.slug, title: l.title }
}

async function load() {
  try {
    link.value = await api(`links/${props.id}`)
    fillForm(link.value)
    tab.value = link.value.kind === 'qr' ? 'design' : 'stats'
    // Keep the URL consistent with the link type (/qr/:id vs /links/:id).
    const want = link.value.kind === 'qr' ? 'qr-detail' : 'link-detail'
    if (route.name !== want) router.replace({ name: want, params: { id: props.id } })
  } catch (e) {
    toast(e.message, 'err')
    router.push({ name: 'qr' })
  }
}
watch(() => props.id, load, { immediate: true })

async function patch(body, message) {
  link.value = await api(`links/${props.id}`, { method: 'PATCH', body })
  fillForm(link.value)
  if (message) toast(message)
}

async function save() {
  error.value = ''
  saving.value = true
  try {
    await patch(form.value, 'Changes saved')
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

async function toggleActive() {
  try {
    await patch({ active: !link.value.active }, link.value.active ? 'Paused. Visitors now see a 404 page.' : 'Activated')
  } catch (e) {
    toast(e.message, 'err')
  }
}

async function convertToQr() {
  try {
    await patch({ kind: 'qr' }, 'Converted to a QR code')
    tab.value = 'design'
    router.replace({ name: 'qr-detail', params: { id: props.id } })
  } catch (e) {
    toast(e.message, 'err')
  }
}

async function copy() {
  toast((await copyText(link.value.short_url)) ? 'Link copied' : 'Copy failed')
}
</script>

<template>
  <div v-if="link" class="stack">
    <RouterLink :to="listRoute" class="back small"><Icon name="back" size="14" /> {{ isQr ? 'QR Codes' : 'Short Links' }}</RouterLink>

    <section class="head">
      <div class="icon-box"><Icon :name="isQr ? 'qr' : 'link'" size="20" /></div>
      <div class="grow title-block">
        <div class="row tight">
          <h1 class="truncate">{{ link.title || link.slug }}</h1>
          <span class="badge" :class="{ on: link.active }">{{ link.active ? 'Active' : 'Paused' }}</span>
        </div>
        <a :href="link.short_url" target="_blank" rel="noopener" class="mono small link">{{ link.short_url }}</a>
      </div>
      <div class="row actions">
        <button class="btn" @click="copy"><Icon name="copy" size="14" /> Copy</button>
        <a class="btn" :href="link.short_url" target="_blank" rel="noopener"><Icon name="external" size="14" /> Open</a>
        <button class="btn" @click="toggleActive"><Icon :name="link.active ? 'pause' : 'play'" size="14" /> {{ link.active ? 'Pause' : 'Activate' }}</button>
        <button v-if="!isQr" class="btn" @click="convertToQr"><Icon name="qr" size="14" /> Make QR code</button>
        <button class="btn danger" @click="deleting = true"><Icon name="trash" size="14" /> Delete</button>
      </div>
    </section>

    <form class="card stack" @submit.prevent="save">
      <div class="row">
        <div class="grow">
          <h2>Destination</h2>
          <p class="muted small sub">
            <template v-if="!isQr">Change where this short link goes.</template>
            <template v-else-if="link.qr_style?.encode === 'direct'">This QR code contains the destination URL directly, so codes already printed keep the old address. Switch QR content to "Short link" to make it editable.</template>
            <template v-else>Change where this QR code goes. Printed codes update instantly.</template>
          </p>
        </div>
        <span class="muted small">{{ link.clicks }} total {{ isQr ? 'scans' : 'clicks' }}</span>
      </div>
      <label class="field">
        Destination URL
        <input v-model="form.target_url" type="url" required />
      </label>
      <div class="two">
        <label class="field">
          Slug
          <input v-model="form.slug" type="text" maxlength="64" required class="mono" />
        </label>
        <label class="field">
          Title
          <input v-model="form.title" type="text" maxlength="200" placeholder="Untitled" />
        </label>
      </div>
      <p v-if="form.slug !== link.slug" class="warn">
        Changing the slug changes the short URL{{ isQr ? ', so QR codes already printed will stop working' : '' }}.
      </p>
      <p v-if="error" class="error">{{ error }}</p>
      <div class="row">
        <button class="btn primary" :disabled="saving || !dirty">{{ saving ? 'Saving…' : 'Save changes' }}</button>
        <button v-if="dirty" type="button" class="btn ghost" @click="fillForm(link)">Discard</button>
      </div>
    </form>

    <div v-if="isQr" class="segmented tabs">
      <button :class="{ on: tab === 'design' }" @click="tab = 'design'"><Icon name="palette" size="14" /> Design</button>
      <button :class="{ on: tab === 'stats' }" @click="tab = 'stats'"><Icon name="chart" size="14" /> Analytics</button>
    </div>
    <h2 v-else class="section-title">Analytics</h2>

    <QrDesigner v-if="isQr && tab === 'design'" :link="link" @saved="(l) => (link = l)" />
    <StatsPanel v-else :link-id="link.id" />

    <ConfirmDeleteDialog v-if="deleting" :link="link" @close="deleting = false" @deleted="router.push(listRoute)" />
  </div>
</template>

<style scoped>
.back { display: inline-flex; align-items: center; gap: 6px; color: var(--muted); justify-self: start; }
.back:hover { color: var(--text); }
.head { display: flex; gap: 14px; align-items: center; flex-wrap: wrap; }
.icon-box {
  width: 44px; height: 44px; border-radius: 10px; display: grid; place-items: center; flex: none;
  background: var(--soft); border: 1px solid var(--border);
}
.title-block { min-width: 200px; }
.tight { gap: 10px; flex-wrap: nowrap; }
.actions { gap: 8px; }
.sub { margin: 2px 0 0; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.tabs { justify-self: start; }
.section-title { margin-top: 4px; }
@media (max-width: 640px) { .two { grid-template-columns: 1fr; } }
</style>
