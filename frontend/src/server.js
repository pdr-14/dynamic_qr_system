import { ref } from 'vue'
import { api } from './api'

/** Info about how this server is reached (public base URL, whether it leaks an IP). */
export const serverInfo = ref(null)

let pending = null
export function loadServerInfo(force = false) {
  if (!pending || force) {
    pending = api('me')
      .then((info) => (serverInfo.value = info))
      .catch(() => { pending = null })
  }
  return pending
}
