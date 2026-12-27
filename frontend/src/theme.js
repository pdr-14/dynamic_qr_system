import { ref } from 'vue'

// Theme preference: 'system' | 'light' | 'dark'. 'system' follows the OS.
const KEY = 'dqr-theme'
const media = window.matchMedia('(prefers-color-scheme: dark)')

function read() {
  try {
    const v = localStorage.getItem(KEY)
    return v === 'light' || v === 'dark' ? v : 'system'
  } catch { return 'system' }
}

export const themePref = ref(read())
/** The theme actually shown: 'light' | 'dark'. */
export const theme = ref('dark')

function apply() {
  theme.value = themePref.value === 'system' ? (media.matches ? 'dark' : 'light') : themePref.value
  document.documentElement.setAttribute('data-theme', theme.value)
}
apply()

media.addEventListener('change', () => themePref.value === 'system' && apply())

export function setTheme(pref) {
  themePref.value = pref
  apply()
  try {
    if (pref === 'system') localStorage.removeItem(KEY)
    else localStorage.setItem(KEY, pref)
  } catch { /* private mode: just don't persist */ }
}
