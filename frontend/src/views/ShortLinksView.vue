<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, copyText } from '../api'
import { toast } from '../toast'
import { formatDate, hostOf, stripScheme, useLinkList } from '../useLinkList'
import { destinationIcon, destinationLabel } from '../linkTypes'
import Icon from '../components/Icon.vue'
import CreateLinkDialog from '../components/CreateLinkDialog.vue'
import ConfirmDeleteDialog from '../components/ConfirmDeleteDialog.vue'

const router = useRouter()
const { links, baseUrl, query, tag, tags, loading, removeLocal, loadOverview, loadTags, toggleTag } = useLinkList('link')

const creating = ref(false)
const deleting = ref(null)
const highlight = ref(null)

function edit(link) {
  router.push({ name: 'link-detail', params: { id: link.id } })
}
async function onCreated(link) {
  creating.value = false
  if (link.type === 'page') {
    toast('Link page created. Add your buttons.')
    return edit(link)
  }
  links.value.unshift(link)
  highlight.value = link.id
  loadOverview()
  loadTags()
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
      <p>Short, editable links and link pages with click analytics.</p>
    </div>
    <button class="btn primary" @click="creating = true"><Icon name="plus" /> New short link</button>
  </div>

  <div class="card table-card">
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

    <div v-if="loading && !links.length" class="empty-state">Loading…</div>

    <div v-else-if="!links.length" class="empty-state">
      <div class="icon-wrap"><Icon name="link" size="20" /></div>
      <strong>{{ query || tag ? 'No links match your filter' : 'No short links yet' }}</strong>
      <span v-if="!query && !tag" class="small">Shorten your first URL to get started.</span>
      <button v-if="!query && !tag" class="btn primary" @click="creating = true"><Icon name="plus" /> New short link</button>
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
              <div v-if="l.tags.length" class="tag-list row-tags">
                <button v-for="t in l.tags" :key="t" class="tag-pill" :title="`Show only “${t}”`" @click="toggleTag(t)">{{ t }}</button>
              </div>
            </td>
            <td class="hide-sm cell-dest">
              <a v-if="l.type === 'url'" :href="l.target_url" target="_blank" rel="noopener" class="muted truncate dest" :title="l.target_url">
                {{ hostOf(l.target_url) }}<span class="path">{{ l.target_url.replace(/^https?:\/\/[^/]+/, '') }}</span>
              </a>
              <a v-else :href="l.short_url" target="_blank" rel="noopener" class="muted dest file" :title="destinationLabel(l)">
                <Icon :name="destinationIcon(l)" size="13" />
                <span class="truncate">{{ destinationLabel(l) }}</span>
              </a>
            </td>
            <td class="num">{{ l.clicks }}</td>
            <td class="hide-sm">
              <span class="badge" :class="{ on: l.active && !l.expired }">{{ !l.active ? 'Paused' : l.expired ? 'Expired' : 'Active' }}</span>
              <Icon v-if="l.has_password" name="lock" size="12" class="muted lock" title="Password protected" />
            </td>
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
.tag-filter {
  display: flex; gap: 6px; overflow-x: auto; padding: 10px 12px; border-bottom: 1px solid var(--border);
  scrollbar-width: none;
}
.row-tags { margin-top: 4px; }
.lock { vertical-align: middle; margin-left: 4px; }
.dest.file { display: flex; align-items: center; gap: 6px; min-width: 0; }
.dest.file svg { flex: none; }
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
