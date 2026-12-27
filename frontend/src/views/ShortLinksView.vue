<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, copyText } from '../api'
import { toast } from '../toast'
import { formatDate, hostOf, stripScheme, useLinkList } from '../useLinkList'
import Icon from '../components/Icon.vue'
import CreateLinkDialog from '../components/CreateLinkDialog.vue'
import ConfirmDeleteDialog from '../components/ConfirmDeleteDialog.vue'

const router = useRouter()
const { links, baseUrl, query, loading, removeLocal, loadOverview } = useLinkList('link')

const creating = ref(false)
const deleting = ref(null)
const highlight = ref(null)

function edit(link) {
  router.push({ name: 'link-detail', params: { id: link.id } })
}
async function onCreated(link) {
  creating.value = false
  links.value.unshift(link)
  highlight.value = link.id
  loadOverview()
  const copied = await copyText(link.short_url)
  toast(copied ? 'Short link created and copied' : 'Short link created')
}
function onDeleted(link) {
  deleting.value = null
  removeLocal(link)
}
async function copy(link) {
  toast((await copyText(link.short_url)) ? 'Link copied' : 'Copy failed')
}
async function makeQr(link) {
  try {
    await api(`links/${link.id}`, { method: 'PATCH', body: { kind: 'qr' } })
    toast('Converted to a QR code')
    router.push({ name: 'qr-detail', params: { id: link.id } })
  } catch (e) {
    toast(e.message, 'err')
  }
}
</script>

<template>
  <div class="page-head">
    <div class="grow">
      <h1>Short Links</h1>
      <p>Short, editable URLs with click analytics.</p>
    </div>
    <button class="btn primary" @click="creating = true"><Icon name="plus" /> New short link</button>
  </div>

  <div class="card table-card">
    <div class="toolbar row">
      <div class="search-box grow">
        <Icon name="search" size="15" />
        <input v-model="query" type="search" placeholder="Search short links…" />
      </div>
    </div>

    <div v-if="loading && !links.length" class="empty-state">Loading…</div>

    <div v-else-if="!links.length" class="empty-state">
      <div class="icon-wrap"><Icon name="link" size="20" /></div>
      <strong>{{ query ? 'No links match your search' : 'No short links yet' }}</strong>
      <span v-if="!query" class="small">Shorten your first URL to get started.</span>
      <button v-if="!query" class="btn primary" @click="creating = true"><Icon name="plus" /> New short link</button>
    </div>

    <div v-else class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Link</th>
            <th class="hide-sm">Destination</th>
            <th class="num">Clicks</th>
            <th class="hide-sm">Status</th>
            <th class="hide-md">Created</th>
            <th class="right">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="l in links" :key="l.id" :class="{ fresh: highlight === l.id }">
            <td class="cell-link">
              <div class="truncate title">{{ l.title || l.slug }}</div>
              <button class="mono small short truncate" title="Copy" @click="copy(l)"><span class="hide-sm">{{ stripScheme(l.short_url).slice(0, -l.slug.length - 1) }}</span>/{{ l.slug }}</button>
            </td>
            <td class="hide-sm cell-dest">
              <a :href="l.target_url" target="_blank" rel="noopener" class="muted truncate dest" :title="l.target_url">
                {{ hostOf(l.target_url) }}<span class="path">{{ l.target_url.replace(/^https?:\/\/[^/]+/, '') }}</span>
              </a>
            </td>
            <td class="num">{{ l.clicks }}</td>
            <td class="hide-sm"><span class="badge" :class="{ on: l.active }">{{ l.active ? 'Active' : 'Paused' }}</span></td>
            <td class="hide-md muted">{{ formatDate(l.created_at) }}</td>
            <td class="right">
              <div class="actions">
                <button class="btn ghost icon" title="Copy link" @click="copy(l)"><Icon name="copy" size="15" /></button>
                <button class="btn ghost icon" title="Create QR code" @click="makeQr(l)"><Icon name="qr" size="15" /></button>
                <button class="btn ghost icon" title="Edit" @click="edit(l)"><Icon name="edit" size="15" /></button>
                <button class="btn ghost icon danger" title="Delete" @click="deleting = l"><Icon name="trash" size="15" /></button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>

  <CreateLinkDialog v-if="creating" kind="link" :base-url="baseUrl" @close="creating = false" @created="onCreated" />
  <ConfirmDeleteDialog v-if="deleting" :link="deleting" @close="deleting = null" @deleted="onDeleted" />
</template>

<style scoped>
.table-card { padding: 0; overflow: hidden; }
.toolbar { padding: 12px; border-bottom: 1px solid var(--border); }
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; table-layout: fixed; }
th {
  text-align: left; font-weight: 500; font-size: 0.75rem; color: var(--muted);
  padding: 10px 16px; border-bottom: 1px solid var(--border); background: var(--soft);
}
td { padding: 12px 16px; border-bottom: 1px solid var(--border); vertical-align: middle; }
tbody tr:last-child td { border-bottom: 0; }
tbody tr:hover { background: var(--hover); }
tr.fresh { animation: flash 2s ease-out; }
@keyframes flash { from { background: var(--ok-soft); } }
th:nth-child(1) { width: 30%; }
th:nth-child(2) { width: 30%; }
th:nth-child(3) { width: 80px; }
th:nth-child(4) { width: 100px; }
th:nth-child(5) { width: 120px; }
th:nth-child(6) { width: 160px; }
.num { text-align: right; font-variant-numeric: tabular-nums; }
.right { text-align: right; }
.title { font-weight: 500; }
.short { display: block; max-width: 100%; padding: 0; border: 0; background: none; cursor: copy; color: var(--accent); text-align: left; }
.short:hover { text-decoration: underline; }
.dest { display: block; }
.dest .path { opacity: 0.6; }
.dest:hover { color: var(--text); }
.actions { display: inline-flex; gap: 2px; }
.btn.danger:hover { color: var(--danger); }
@media (max-width: 900px) { .hide-md { display: none; } th:nth-child(1) { width: auto; } }
@media (max-width: 640px) { .hide-sm { display: none; } th:nth-child(6) { width: 140px; } td, th { padding-left: 12px; padding-right: 12px; } }
</style>
