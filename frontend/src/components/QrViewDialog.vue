<script setup>
import { ref } from 'vue'
import { api, copyText, downloadBlob } from '../api'
import { toast } from '../toast'
import { formatSize } from '../useLinkList'
import { destinationIcon, destinationLabel, isStatic } from '../linkTypes'
import Icon from './Icon.vue'
import Modal from './Modal.vue'
import QrThumb from './QrThumb.vue'

const props = defineProps({ link: { type: Object, required: true } })
const emit = defineEmits(['close', 'edit'])
const size = ref(1024)

async function download(fmt) {
  try {
    const blob = await api(`links/${props.link.id}/qr.${fmt}?size=${size.value}`, { blob: true })
    downloadBlob(blob, `qr-${props.link.slug}.${fmt}`)
  } catch (e) {
    toast(e.message, 'err')
  }
}
async function copy() {
  toast((await copyText(props.link.short_url)) ? 'Link copied' : 'Copy failed')
}
</script>

<template>
  <Modal :title="link.title || link.slug" width="420px" @close="emit('close')">
    <div class="stack">
      <QrThumb :link="link" :size="640" class="big" />
      <div class="info">
        <div v-if="link.type !== 'wifi'" class="row line">
          <span class="muted small label">Short URL</span>
          <a :href="link.short_url" target="_blank" rel="noopener" class="mono small grow truncate link">{{ link.short_url }}</a>
          <button class="btn ghost icon" title="Copy" @click="copy"><Icon name="copy" size="14" /></button>
        </div>
        <div class="row line">
          <span class="muted small label">Opens</span>
          <Icon :name="destinationIcon(link)" size="14" class="muted" />
          <a v-if="link.file" :href="link.short_url" target="_blank" rel="noopener" class="small grow truncate">{{ link.file.name }} <span class="muted">· {{ formatSize(link.file.size) }}</span></a>
          <a v-else-if="link.type === 'url'" :href="link.target_url" target="_blank" rel="noopener" class="small grow truncate">{{ link.target_url }}</a>
          <span v-else class="small grow truncate">{{ destinationLabel(link) }}</span>
        </div>
        <div class="row line">
          <span class="muted small label">QR contains</span>
          <span class="small grow">{{ isStatic(link) ? 'The content itself (static, not tracked)' : 'Short link (dynamic)' }}</span>
        </div>
        <div v-if="link.has_password || link.expires_at" class="row line">
          <span class="muted small label">Access</span>
          <span class="small grow">
            <template v-if="link.has_password">Password protected</template>
            <template v-if="link.has_password && link.expires_at"> · </template>
            <template v-if="link.expires_at">{{ link.expired ? 'Expired' : 'Expires' }} {{ new Date(link.expires_at).toLocaleString() }}</template>
          </span>
        </div>
        <div v-if="link.tags?.length" class="row line">
          <span class="muted small label">Tags</span>
          <span class="tag-list grow"><span v-for="t in link.tags" :key="t" class="tag-pill">{{ t }}</span></span>
        </div>
        <div class="row line">
          <span class="muted small label">Scans</span>
          <span class="small grow">{{ link.type === 'wifi' ? 'Not tracked' : link.clicks }}</span>
          <span class="badge" :class="{ on: link.active && !link.expired }">{{ !link.active ? 'Paused' : link.expired ? 'Expired' : 'Active' }}</span>
        </div>
      </div>
      <div class="row dl">
        <select v-model.number="size" class="size" aria-label="Download size">
          <option :value="512">512 px</option>
          <option :value="1024">1024 px</option>
          <option :value="2048">2048 px</option>
          <option :value="4096">4096 px</option>
        </select>
        <button class="btn grow" @click="download('png')"><Icon name="download" size="14" /> PNG</button>
        <button class="btn grow" @click="download('svg')"><Icon name="download" size="14" /> SVG</button>
      </div>
    </div>
    <template #footer>
      <button class="btn" @click="emit('close')">Close</button>
      <button class="btn primary" @click="emit('edit', link)"><Icon name="edit" size="14" /> Edit</button>
    </template>
  </Modal>
</template>

<style scoped>
.big { border: 1px solid var(--border); }
.info { display: grid; border: 1px solid var(--border); border-radius: var(--radius-sm); }
.line { padding: 8px 12px; gap: 10px; flex-wrap: nowrap; min-height: 44px; }
.line + .line { border-top: 1px solid var(--border); }
.label { width: 84px; flex: none; }
.dl { flex-wrap: nowrap; gap: 8px; }
.size { width: auto; }
</style>
