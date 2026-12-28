<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { copyText } from '../api'
import { toast } from '../toast'
import { formatDate, stripScheme, useLinkList } from '../useLinkList'
import { destinationIcon, destinationLabel, isStatic } from '../linkTypes'
import Icon from '../components/Icon.vue'
import QrThumb from '../components/QrThumb.vue'
import CreateLinkDialog from '../components/CreateLinkDialog.vue'
import ConfirmDeleteDialog from '../components/ConfirmDeleteDialog.vue'
import QrViewDialog from '../components/QrViewDialog.vue'

const router = useRouter()
const { links, overview, baseUrl, query, tag, tags, loading, removeLocal, toggleTag } = useLinkList('qr')

const creating = ref(false)
const viewing = ref(null)
const deleting = ref(null)

const stats = computed(() => [
  { label: 'QR codes', value: overview.value?.qr_codes ?? '–' },
  { label: 'Short links', value: overview.value?.short_links ?? '–' },
  { label: 'Total scans & clicks', value: overview.value?.clicks ?? '–' },
  { label: 'Last 7 days', value: overview.value?.clicks_7d ?? '–' },
])

function edit(link) {
  router.push({ name: 'qr-detail', params: { id: link.id } })
}
function onCreated(link) {
  creating.value = false
  toast('QR code created')
  edit(link)
}
function onDeleted(link) {
  deleting.value = null
  removeLocal(link)
}
async function copy(link) {
  toast((await copyText(link.short_url)) ? 'Link copied' : 'Copy failed')
}
</script>

<template>
  <div class="page-head">
    <div class="grow">
      <h1>QR Codes</h1>
      <p>Websites, files, link pages, contacts, Wi-Fi and more. Change what they open without reprinting.</p>
    </div>
    <button class="btn primary" @click="creating = true"><Icon name="plus" /> New QR code</button>
  </div>

  <div class="stat-grid">
    <div v-for="s in stats" :key="s.label" class="card stat">
      <div class="label">{{ s.label }}</div>
      <div class="value">{{ s.value }}</div>
    </div>
  </div>

  <div class="toolbar row">
    <div class="search-box grow">
      <Icon name="search" size="15" />
      <input v-model="query" type="search" placeholder="Search titles, tags, files, numbers, URLs…" />
    </div>
  </div>
  <div v-if="tags.length" class="tag-filter">
    <button class="chip" :class="{ on: !tag }" @click="tag = ''">All</button>
    <button v-for="t in tags" :key="t.tag" class="chip" :class="{ on: tag === t.tag }" @click="toggleTag(t.tag)">
      {{ t.tag }} <span class="count">{{ t.count }}</span>
    </button>
  </div>

  <div v-if="loading && !links.length" class="grid">
    <div v-for="i in 4" :key="i" class="card skeleton" />
  </div>

  <div v-else-if="!links.length" class="card empty-state">
    <div class="icon-wrap"><Icon name="qr" size="20" /></div>
    <strong>{{ query || tag ? 'No QR codes match your filter' : 'No QR codes yet' }}</strong>
    <span v-if="!query && !tag" class="small">Create your first dynamic QR code to get started.</span>
    <button v-if="!query && !tag" class="btn primary" @click="creating = true"><Icon name="plus" /> New QR code</button>
  </div>

  <div v-else class="grid">
    <article v-for="l in links" :key="l.id" class="card qr-card">
      <button class="thumb-btn" title="View" @click="viewing = l">
        <QrThumb :link="l" />
      </button>
      <div class="meta">
        <div class="row tight">
          <h2 class="grow truncate">{{ l.title || l.slug }}</h2>
          <span v-if="l.has_password" class="badge icon-badge" title="Password protected"><Icon name="lock" size="11" /></span>
          <span v-if="isStatic(l)" class="badge" title="This QR code holds its content directly: not editable or tracked after printing">Static</span>
          <span class="badge" :class="{ on: l.active && !l.expired }">{{ !l.active ? 'Paused' : l.expired ? 'Expired' : 'Active' }}</span>
        </div>
        <span v-if="l.type === 'wifi'" class="small muted">Joins Wi-Fi when scanned</span>
        <button v-else class="mono small short truncate" title="Copy link" @click="copy(l)">{{ stripScheme(l.short_url) }}</button>
        <div class="muted small dest">
          <Icon :name="destinationIcon(l)" size="12" />
          <span class="truncate">{{ destinationLabel(l) }}</span>
        </div>
        <div v-if="l.tags.length" class="tag-list tags">
          <button v-for="t in l.tags" :key="t" class="tag-pill" :title="`Show only “${t}”`" @click="toggleTag(t)">{{ t }}</button>
        </div>
        <div class="muted small foot">
          <span v-if="l.type === 'wifi'">Not tracked</span>
          <span v-else><Icon name="chart" size="12" /> {{ l.clicks }} scans</span>
          <span>{{ formatDate(l.created_at) }}</span>
        </div>
      </div>
      <div class="actions">
        <button class="btn sm" @click="viewing = l"><Icon name="eye" size="14" /> View</button>
        <button class="btn sm" @click="edit(l)"><Icon name="edit" size="14" /> Edit</button>
        <button class="btn sm danger icon-only" title="Delete" aria-label="Delete" @click="deleting = l"><Icon name="trash" size="14" /></button>
      </div>
    </article>
  </div>

  <CreateLinkDialog v-if="creating" kind="qr" :base-url="baseUrl" @close="creating = false" @created="onCreated" />
  <QrViewDialog v-if="viewing" :link="viewing" @close="viewing = null" @edit="edit" />
  <ConfirmDeleteDialog v-if="deleting" :link="deleting" @close="deleting = null" @deleted="onDeleted" />
</template>

<style scoped>
.toolbar { margin-bottom: 12px; }
.tag-filter { display: flex; gap: 6px; overflow-x: auto; padding-bottom: 4px; margin-bottom: 12px; scrollbar-width: none; }
.dest { display: flex; align-items: center; gap: 4px; min-width: 0; }
.dest svg { flex: none; }
.tags { margin-top: 4px; }
.icon-badge { padding: 0 6px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 14px; }
.qr-card { padding: 12px; display: grid; gap: 12px; transition: border-color 0.12s; }
.qr-card:hover { border-color: var(--border-strong); }
.thumb-btn { padding: 0; border: 1px solid var(--border); border-radius: 8px; background: none; cursor: zoom-in; overflow: hidden; }
.meta { display: grid; gap: 2px; min-width: 0; padding: 0 2px; }
.meta h2 { font-size: 0.9rem; }
.tight { gap: 8px; flex-wrap: nowrap; margin-bottom: 2px; }
.short {
  justify-self: start; max-width: 100%; padding: 0; border: 0; background: none; cursor: copy;
  color: var(--accent); text-align: left;
}
.short:hover { text-decoration: underline; }
.foot { display: flex; justify-content: space-between; margin-top: 6px; }
.foot span { display: inline-flex; align-items: center; gap: 4px; }
.actions { display: flex; gap: 6px; }
.actions .btn:not(.icon-only) { flex: 1; }
.actions .btn.icon-only { width: 30px; padding: 0; flex: none; }
.skeleton { height: 360px; animation: pulse 1.2s ease-in-out infinite alternate; }
@keyframes pulse { to { opacity: 0.5; } }
</style>
