import { onMounted, ref, watch } from 'vue'
import { api } from './api'
import { toast } from './toast'
import { loadServerInfo, serverInfo } from './server'

/** Shared state for the QR-code and short-link list pages. */
export function useLinkList(kind) {
  const links = ref([])
  const overview = ref(null)
  const baseUrl = ref(location.origin)
  const query = ref('')
  const tag = ref('')
  const tags = ref([]) // [{ tag, count }] for this list's kind
  const loading = ref(true)

  async function load() {
    loading.value = true
    try {
      const q = query.value.trim()
      let path = `links?kind=${kind}`
      if (q) path += `&q=${encodeURIComponent(q)}`
      if (tag.value) path += `&tag=${encodeURIComponent(tag.value)}`
      links.value = await api(path)
    } catch (e) {
      toast(e.message, 'err')
    } finally {
      loading.value = false
    }
  }

  async function loadTags() {
    try {
      tags.value = await api(`tags?kind=${kind}`)
      if (tag.value && !tags.value.some((t) => t.tag === tag.value)) tag.value = ''
    } catch { /* handled in api() */ }
  }

  function toggleTag(t) {
    tag.value = tag.value === t ? '' : t
  }
  watch(tag, load)

  async function loadOverview() {
    try {
      overview.value = await api('overview')
    } catch { /* handled in api() */ }
  }

  let timer
  watch(query, () => {
    clearTimeout(timer)
    timer = setTimeout(load, 250)
  })

  onMounted(async () => {
    load()
    loadOverview()
    loadTags()
    await loadServerInfo()
    if (serverInfo.value) baseUrl.value = serverInfo.value.base_url
  })

  function removeLocal(link) {
    links.value = links.value.filter((l) => l.id !== link.id)
    loadOverview()
    loadTags()
  }

  return {
    links, overview, baseUrl, query, tag, tags, loading,
    load, loadOverview, loadTags, toggleTag, removeLocal,
  }
}

/** Short text for where a link goes: the file name, or the destination host. */
export function destinationLabel(link) {
  return link.file ? link.file.name : hostOf(link.target_url)
}

export function formatSize(bytes) {
  if (bytes == null) return ''
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

export function hostOf(url) {
  try {
    return new URL(url).host
  } catch {
    return url
  }
}

export function formatDate(iso) {
  return new Date(iso).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
}

export function stripScheme(url) {
  return url.replace(/^https?:\/\//, '')
}
