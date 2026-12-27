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
  const loading = ref(true)

  async function load() {
    loading.value = true
    try {
      const q = query.value.trim()
      links.value = await api(`links?kind=${kind}${q ? `&q=${encodeURIComponent(q)}` : ''}`)
    } catch (e) {
      toast(e.message, 'err')
    } finally {
      loading.value = false
    }
  }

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
    await loadServerInfo()
    if (serverInfo.value) baseUrl.value = serverInfo.value.base_url
  })

  function removeLocal(link) {
    links.value = links.value.filter((l) => l.id !== link.id)
    loadOverview()
  }

  return { links, overview, baseUrl, query, loading, load, loadOverview, removeLocal }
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
