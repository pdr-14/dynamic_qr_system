<script setup>
import { computed, ref, watch } from 'vue'
import { api, auth } from '../api'
import { toast } from '../toast'
import Icon from '../components/Icon.vue'
import { setTheme, themePref } from '../theme'
import { loadServerInfo, serverInfo } from '../server'

const themes = [
  { value: 'system', label: 'System', icon: 'monitor' },
  { value: 'light', label: 'Light', icon: 'sun' },
  { value: 'dark', label: 'Dark', icon: 'moon' },
]

// ---------------------------------------------------------------- public address
const baseUrl = ref('')
const urlBusy = ref(false)
const urlError = ref('')

loadServerInfo(true)
watch(serverInfo, (info) => { if (info) baseUrl.value = info.saved_base_url || '' }, { immediate: true })

const urlDirty = computed(() => baseUrl.value.trim().replace(/\/+$/, '') !== (serverInfo.value?.saved_base_url || ''))
const sourceNote = computed(() => {
  const info = serverInfo.value
  if (!info) return ''
  if (info.base_url_source === 'settings') return 'Saved here. This overrides the BASE_URL environment variable.'
  if (info.base_url_source === 'env') return 'Coming from the BASE_URL environment variable. Save an address here to override it.'
  return 'Not set, so the address this page was opened with is used.'
})

async function saveUrl(value) {
  urlBusy.value = true
  urlError.value = ''
  try {
    serverInfo.value = await api('settings/base-url', { method: 'PUT', body: { base_url: value } })
    baseUrl.value = serverInfo.value.saved_base_url || ''
    toast(value ? 'Public address saved' : 'Public address cleared')
  } catch (e) {
    urlError.value = e.message
  } finally {
    urlBusy.value = false
  }
}

// ---------------------------------------------------------------- password
const MIN = 8
const current = ref('')
const next = ref('')
const confirm = ref('')
const pwBusy = ref(false)
const pwError = ref('')

const pwProblem = computed(() => {
  if (next.value && next.value.length < MIN) return `Use at least ${MIN} characters.`
  if (confirm.value && confirm.value !== next.value) return 'The new passwords do not match.'
  return ''
})
const canChange = computed(() => current.value && next.value.length >= MIN && next.value === confirm.value && !pwBusy.value)

async function changePassword() {
  if (!canChange.value) return
  pwBusy.value = true
  pwError.value = ''
  try {
    const { token } = await api('password', {
      method: 'POST',
      body: { current_password: current.value, new_password: next.value },
    })
    auth.set(token)
    current.value = next.value = confirm.value = ''
    toast('Password changed. Other sessions were signed out.')
  } catch (e) {
    pwError.value = e.message
  } finally {
    pwBusy.value = false
  }
}
</script>

<template>
  <div class="page-head">
    <div class="grow">
      <h1>Settings</h1>
      <p>Appearance, the public address used in links, and your admin password.</p>
    </div>
  </div>

  <div class="sections">
    <!-- Appearance -->
    <section class="card section wide">
      <header class="sec-head">
        <span class="sec-icon"><Icon name="palette" size="16" /></span>
        <div>
          <h2>Appearance</h2>
          <p class="muted small">Saved in this browser.</p>
        </div>
      </header>
      <div class="theme-grid" role="radiogroup" aria-label="Theme">
        <button
          v-for="t in themes" :key="t.value" type="button" role="radio"
          class="theme-opt" :class="{ on: themePref === t.value }" :aria-checked="themePref === t.value"
          @click="setTheme(t.value)"
        >
          <span class="swatch" :class="t.value"><span /><span /></span>
          <span class="opt-label"><Icon :name="t.icon" size="14" /> {{ t.label }}</span>
        </button>
      </div>
    </section>

    <!-- Public address -->
    <section class="card section">
      <header class="sec-head">
        <span class="sec-icon"><Icon name="globe" size="16" /></span>
        <div>
          <h2>Public address</h2>
          <p class="muted small">Short links and QR codes are built from this address, so it should be your domain.</p>
        </div>
      </header>

      <form class="stack" @submit.prevent="saveUrl(baseUrl.trim())">
        <label class="field">
          Base URL
          <input v-model="baseUrl" type="url" inputmode="url" class="mono" placeholder="https://go.example.com" spellcheck="false" />
        </label>

        <div v-if="serverInfo" class="current small">
          <span class="muted">In use now</span>
          <strong class="mono">{{ serverInfo.base_url }}</strong>
          <p class="muted">{{ sourceNote }}</p>
        </div>

        <p class="muted small hint">
          QR codes contain the full short link, including this address. Codes already printed keep
          the address they were made with, so they only keep working while that domain still points here.
        </p>

        <p v-if="serverInfo?.exposes_server_address" class="notice small">
          <Icon name="alert" size="14" />
          <span>This address is an IP or local hostname. Anyone who scans a code will see it, and printed codes stop working if it changes. Use a domain before you print.</span>
        </p>
        <p v-if="urlError" class="error">{{ urlError }}</p>

        <div class="row actions">
          <button v-if="serverInfo?.saved_base_url" type="button" class="btn" :disabled="urlBusy" @click="saveUrl('')">Clear</button>
          <button class="btn primary" :disabled="urlBusy || !urlDirty || !baseUrl.trim()">{{ urlBusy ? 'Saving…' : 'Save address' }}</button>
        </div>
      </form>
    </section>

    <!-- Password -->
    <section class="card section">
      <header class="sec-head">
        <span class="sec-icon"><Icon name="key" size="16" /></span>
        <div>
          <h2>Admin password</h2>
          <p class="muted small">Changing it signs out every other browser.</p>
        </div>
      </header>

      <form class="stack" @submit.prevent="changePassword">
        <!-- Hidden username helps password managers save the new password. -->
        <input type="text" autocomplete="username" value="admin" hidden readonly />
        <label class="field">
          Current password
          <input v-model="current" type="password" autocomplete="current-password" required />
        </label>
        <div class="two">
          <label class="field">
            New password
            <input v-model="next" type="password" autocomplete="new-password" :minlength="MIN" required />
          </label>
          <label class="field">
            Confirm new password
            <input v-model="confirm" type="password" autocomplete="new-password" required />
          </label>
        </div>
        <p v-if="pwError" class="error">{{ pwError }}</p>
        <p v-else-if="pwProblem" class="warn">{{ pwProblem }}</p>
        <p class="muted small hint">Forgot it? Run <code>python main.py --reset-password</code> on the server.</p>
        <div class="row actions">
          <button class="btn primary" :disabled="!canChange">{{ pwBusy ? 'Saving…' : 'Change password' }}</button>
        </div>
      </form>
    </section>
  </div>
</template>

<style scoped>
.sections { display: grid; gap: 16px; align-items: start; }
@media (min-width: 900px) {
  .sections { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .sections > .wide { grid-column: 1 / -1; }
}
.section { padding: 22px 24px; display: grid; gap: 18px; }
.sec-head { display: flex; gap: 14px; align-items: flex-start; }
.sec-head h2 { font-size: 0.95rem; font-weight: 600; margin: 0; }
.sec-head p { margin: 3px 0 0; }
.sec-icon {
  flex: none; width: 34px; height: 34px; border-radius: 10px; display: grid; place-items: center;
  background: var(--soft); border: 1px solid var(--border); color: var(--muted);
}

.theme-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
.theme-opt {
  display: grid; gap: 10px; padding: 10px; border-radius: 14px; cursor: pointer; text-align: left;
  background: transparent; border: 1px solid var(--border); color: var(--muted); font: inherit;
}
.theme-opt:hover { background: var(--hover); color: var(--text); }
.theme-opt:focus-visible { outline: none; box-shadow: 0 0 0 3px var(--ring); }
.theme-opt.on { border-color: var(--border-strong); color: var(--text); box-shadow: 0 0 0 1px var(--border-strong); }
.opt-label { display: inline-flex; align-items: center; gap: 7px; font-size: 0.8125rem; font-weight: 500; padding: 0 2px; }
.swatch { height: 64px; border-radius: 9px; display: flex; overflow: hidden; border: 1px solid var(--border); }
.swatch span { flex: 1; position: relative; }
.swatch span::after { content: ''; position: absolute; left: 12%; right: 12%; top: 30%; height: 8px; border-radius: 4px; box-shadow: 0 14px 0 -1px currentColor; background: currentColor; opacity: 0.35; }
.swatch.light span { background: #fafafa; color: #3f3f46; }
.swatch.dark span { background: #09090b; color: #d4d4d8; }
.swatch.system span:first-child { background: #fafafa; color: #3f3f46; }
.swatch.system span:last-child { background: #09090b; color: #d4d4d8; }

.current { display: grid; gap: 2px; padding: 12px 14px; border-radius: 12px; background: var(--soft); border: 1px solid var(--border); }
.current strong { font-weight: 500; word-break: break-all; }
.current p { margin: 4px 0 0; }
.notice {
  display: flex; gap: 9px; align-items: flex-start; margin: 0; padding: 10px 12px; border-radius: 12px;
  color: var(--text); background: color-mix(in srgb, var(--warn) 12%, transparent);
  border: 1px solid color-mix(in srgb, var(--warn) 30%, transparent);
}
.notice svg { color: var(--warn); flex: none; margin-top: 2px; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.actions { justify-content: flex-end; }
.hint { margin: 0; }
.hint code { font-family: var(--mono); font-size: 0.75rem; }
@media (max-width: 640px) {
  .section { padding: 18px 16px; }
  .two { grid-template-columns: 1fr; }
  .theme-grid { gap: 8px; }
  .swatch { height: 48px; }
}
</style>
