import { ref } from 'vue'

// Theme preference: 'light' | 'dark'. Until the user picks one, we follow the OS.
const KEY = 'dqr-theme'
const media = window.matchMedia('(prefers-color-scheme: dark)')

function read() {
  try { return localStorage.getItem(KEY) } catch { return null }
}

const stored = read()
export const theme = ref(stored === 'light' || stored === 'dark' ? stored : media.matches ? 'dark' : 'light')

function apply(value) {
  document.documentElement.setAttribute('data-theme', value)
}
apply(theme.value)

// Follow OS changes only while the user hasn't made an explicit choice.
media.addEventListener('change', (e) => {
  if (!read()) {
    theme.value = e.matches ? 'dark' : 'light'
    apply(theme.value)
  }
})

export function toggleTheme() {
  theme.value = theme.value === 'dark' ? 'light' : 'dark'
  apply(theme.value)
  try { localStorage.setItem(KEY, theme.value) } catch { /* private mode: just don't persist */ }
}
