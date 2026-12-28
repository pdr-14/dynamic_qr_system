// What a QR code or short link can open. Mirrors app/content.py.

export const TYPES = [
  { value: 'url', label: 'Website', icon: 'globe' },
  { value: 'file', label: 'File', icon: 'file' },
  { value: 'page', label: 'Link page', icon: 'layout' },
  { value: 'vcard', label: 'Contact', icon: 'user' },
  { value: 'wifi', label: 'Wi-Fi', icon: 'wifi', qrOnly: true },
  { value: 'phone', label: 'Call', icon: 'phone' },
  { value: 'sms', label: 'SMS', icon: 'message' },
  { value: 'email', label: 'Email', icon: 'mail' },
]

export const CONTENT_TYPES = new Set(['page', 'vcard', 'wifi', 'phone', 'sms', 'email'])
/** Only reachable through the short link. */
export const SHORT_ONLY = new Set(['file', 'page'])
/** Only works with the content inside the code. */
export const STATIC_ONLY = new Set(['wifi'])

/** Second option of the "QR content" switch for each type. */
export const DIRECT_LABEL = {
  url: 'Destination URL',
  vcard: 'Contact details',
  phone: 'Phone number',
  sms: 'Number & message',
  email: 'Email address',
}

export function typeInfo(type) {
  return TYPES.find((t) => t.value === type) || TYPES[0]
}

export function emptyContent(type) {
  switch (type) {
    case 'page': return { title: '', bio: '', avatar: null, theme: 'dark', button_color: '', items: [] }
    case 'vcard': return { first_name: '', last_name: '', org: '', job_title: '', phone: '', email: '', website: '', address: '', note: '' }
    case 'wifi': return { ssid: '', password: '', security: 'WPA', hidden: false }
    case 'phone': return { number: '' }
    case 'sms': return { number: '', message: '' }
    case 'email': return { to: '', subject: '', body: '' }
    default: return {}
  }
}

/** The text a link's QR code holds right now. */
export function encodedData(link, encode = link.qr_style?.encode) {
  if (STATIC_ONLY.has(link.type)) return link.direct_data || link.short_url
  if (SHORT_ONLY.has(link.type) || encode !== 'direct' || !link.direct_data) return link.short_url
  return link.direct_data
}

export function isStatic(link) {
  return STATIC_ONLY.has(link.type) || (!SHORT_ONLY.has(link.type) && link.qr_style?.encode === 'direct')
}

/** Icon name for a link's destination. */
export function destinationIcon(link) {
  if (link.type === 'file') return link.file?.mime === 'application/pdf' ? 'file' : 'image'
  return typeInfo(link.type).icon
}

/** One-line summary of where a link goes. */
export function destinationLabel(link) {
  const c = link.content || {}
  switch (link.type) {
    case 'file': return link.file?.name || 'File'
    case 'page': return `Link page · ${c.items?.length || 0} button${c.items?.length === 1 ? '' : 's'}`
    case 'vcard': return [c.first_name, c.last_name].filter(Boolean).join(' ') || c.org || 'Contact'
    case 'wifi': return `Wi-Fi · ${c.ssid}`
    case 'phone': return `Call ${c.number}`
    case 'sms': return `SMS ${c.number}`
    case 'email': return `Email ${c.to}`
    default: return hostOf(link.target_url)
  }
}

/** A sensible title for a new link when none is typed. */
export function defaultTitle(type, content) {
  const c = content || {}
  switch (type) {
    case 'page': return c.title || ''
    case 'vcard': return [c.first_name, c.last_name].filter(Boolean).join(' ') || c.org || ''
    case 'wifi': return c.ssid ? `Wi-Fi ${c.ssid}` : ''
    case 'phone': return c.number ? `Call ${c.number}` : ''
    case 'sms': return c.number ? `SMS ${c.number}` : ''
    case 'email': return c.to ? `Email ${c.to}` : ''
    default: return ''
  }
}

function hostOf(url) {
  try {
    return new URL(url).host
  } catch {
    return url
  }
}

/** Deep equality that ignores key order (for "unsaved changes" checks). */
export function same(a, b) {
  return stable(a) === stable(b)
}
function stable(v) {
  if (Array.isArray(v)) return `[${v.map(stable).join(',')}]`
  if (v && typeof v === 'object') return `{${Object.keys(v).sort().map((k) => `${k}:${stable(v[k])}`).join(',')}}`
  return JSON.stringify(v ?? null)
}

export function clone(v) {
  return JSON.parse(JSON.stringify(v))
}

/** Phone keyboards often omit the scheme; accept "example.com" and add https://. */
export function normalizeUrl(raw) {
  const v = raw.trim()
  return /^[a-z][a-z0-9+.-]*:\/\//i.test(v) ? v : `https://${v}`
}
