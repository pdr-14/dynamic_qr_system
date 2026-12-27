// Keeps rendered QR thumbnails as object URLs for the whole session, so moving
// between pages shows them instantly instead of fetching each one again.
// One entry per link and size: a newer version replaces (and frees) the older one.
const byLink = new Map() // "id|size" -> { key, url }

export const thumbCache = {
  get(key, slot) {
    const hit = byLink.get(slot)
    return hit && hit.key === key ? hit.url : ''
  },
  set(key, slot, blob) {
    const old = byLink.get(slot)
    if (old && old.key === key) return old.url
    const url = URL.createObjectURL(blob)
    byLink.set(slot, { key, url })
    // Delay freeing the old URL so an <img> still showing it doesn't flash.
    if (old) setTimeout(() => URL.revokeObjectURL(old.url), 2000)
    return url
  },
}
