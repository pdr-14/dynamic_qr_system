<script setup>
import { computed, ref, watch } from 'vue'
import { api, auth, copyText, downloadBlob } from '../api'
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

// ---------------------------------------------------------------- API keys
const keys = ref([])
const keyName = ref('')
const keyBusy = ref(false)
const newKey = ref(null) // { name, key } shown once
const revoking = ref(null)

async function loadKeys() {
  try { keys.value = await api('keys') } catch { /* handled in api() */ }
}
loadKeys()

async function createKey() {
  if (!keyName.value.trim()) return
  keyBusy.value = true
  try {
    const k = await api('keys', { method: 'POST', body: { name: keyName.value.trim() } })
    newKey.value = k
    keyName.value = ''
    loadKeys()
  } catch (e) {
    toast(e.message, 'err')
  } finally {
    keyBusy.value = false
  }
}
async function revokeKey(k) {
  try {
    await api(`keys/${k.id}`, { method: 'DELETE' })
    revoking.value = null
    toast(`“${k.name}” revoked`)
    loadKeys()
  } catch (e) {
    toast(e.message, 'err')
  }
}
async function copyKey() {
  toast((await copyText(newKey.value.key)) ? 'Key copied' : 'Copy failed')
}
const apiBase = computed(() => `${serverInfo.value?.base_url || location.origin}/api`)

// ---------------------------------------------------------------- backup & restore
const backupBusy = ref(false)
const restoreFile = ref(null)
const restoreBusy = ref(false)

async function downloadBackup() {
  backupBusy.value = true
  try {
    const blob = await api('backup', { blob: true })
    const stamp = new Date().toISOString().slice(0, 16).replace(/[-:T]/g, '')
    downloadBlob(blob, `dynamic-qr-backup-${stamp}.zip`)
  } catch (e) {
    toast(e.message, 'err')
  } finally {
    backupBusy.value = false
  }
}
function pickRestore(e) {
  restoreFile.value = e.target.files?.[0] || null
  e.target.value = ''
}
async function restore() {
  restoreBusy.value = true
  try {
    const fd = new FormData()
    fd.append('file', restoreFile.value)
    const r = await api('restore', { method: 'POST', body: fd })
    auth.set(r.token)
    restoreFile.value = null
    toast(`Restored ${r.links} links and ${r.files} files`)
    loadKeys()
    loadServerInfo(true)
  } catch (e) {
    toast(e.message, 'err')
  } finally {
    restoreBusy.value = false
  }
}

// ---------------------------------------------------------------- CSV
const importKind = ref('link')
const importBusy = ref(false)
const importResult = ref(null)

async function exportCsv() {
  try {
    const blob = await api('export.csv', { blob: true })
    downloadBlob(blob, `links-${new Date().toISOString().slice(0, 10)}.csv`)
  } catch (e) {
    toast(e.message, 'err')
  }
}
async function importCsv(e) {
  const file = e.target.files?.[0]
  e.target.value = ''
  if (!file) return
  importBusy.value = true
  importResult.value = null
  try {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('kind', importKind.value)
    importResult.value = await api('import', { method: 'POST', body: fd })
    toast(`Imported ${importResult.value.created} link${importResult.value.created === 1 ? '' : 's'}`)
  } catch (err) {
    toast(err.message, 'err')
  } finally {
    importBusy.value = false
  }
}

function formatWhen(iso) {
  return iso ? new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : 'Never'
}
</script>

<template>
  <div class="page-head">
    <div class="grow">
      <h1>Settings</h1>
      <p>Appearance, public address, password, API keys and your data.</p>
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

    <!-- API keys -->
    <section class="card section wide">
      <header class="sec-head">
        <span class="sec-icon"><Icon name="code" size="16" /></span>
        <div>
          <h2>API keys</h2>
          <p class="muted small">
            Let other software create and manage links. Send the key as <code>Authorization: Bearer &lt;key&gt;</code>
            to <span class="mono">{{ apiBase }}</span>. Docs: <a class="link" href="api/docs" target="_blank" rel="noopener">/api/docs</a>.
            Keys can't change the password, manage keys or touch backups.
          </p>
        </div>
      </header>

      <div v-if="newKey" class="new-key">
        <div class="small"><strong>{{ newKey.name }}</strong>: copy this key now. It won't be shown again.</div>
        <div class="row tight nowrap">
          <code class="mono key grow">{{ newKey.key }}</code>
          <button type="button" class="btn sm" @click="copyKey"><Icon name="copy" size="14" /> Copy</button>
          <button type="button" class="btn sm ghost" @click="newKey = null">Done</button>
        </div>
      </div>

      <form class="row tight nowrap" @submit.prevent="createKey">
        <input v-model="keyName" type="text" maxlength="60" placeholder="Key name, e.g. Website, POS, Zapier" aria-label="Key name" />
        <button class="btn primary" :disabled="keyBusy || !keyName.trim()"><Icon name="plus" size="14" /> Create key</button>
      </form>

      <div v-if="keys.length" class="key-list">
        <div v-for="k in keys" :key="k.id" class="key-row">
          <div class="grow">
            <div class="small"><strong>{{ k.name }}</strong> <span class="mono muted">{{ k.prefix }}…</span></div>
            <div class="muted small">Created {{ formatWhen(k.created_at) }} · Last used {{ formatWhen(k.last_used_at) }}</div>
          </div>
          <template v-if="revoking === k.id">
            <button type="button" class="btn sm ghost" @click="revoking = null">Cancel</button>
            <button type="button" class="btn sm danger-solid" @click="revokeKey(k)">Revoke</button>
          </template>
          <button v-else type="button" class="btn sm danger" @click="revoking = k.id">Revoke</button>
        </div>
      </div>
      <p v-else class="muted small hint">No API keys yet.</p>
    </section>

    <!-- Backup -->
    <section class="card section">
      <header class="sec-head">
        <span class="sec-icon"><Icon name="archive" size="16" /></span>
        <div>
          <h2>Backup &amp; restore</h2>
          <p class="muted small">One zip with every link, QR design, logo, uploaded file and click. Keep a copy somewhere safe.</p>
        </div>
      </header>
      <div class="row actions start">
        <button type="button" class="btn primary" :disabled="backupBusy" @click="downloadBackup">
          <Icon name="download" size="14" /> {{ backupBusy ? 'Preparing…' : 'Download backup' }}
        </button>
        <label class="btn">
          <Icon name="upload" size="14" /> Restore from backup…
          <input type="file" accept=".zip,application/zip" hidden @change="pickRestore" />
        </label>
      </div>
      <div v-if="restoreFile" class="notice small">
        <Icon name="alert" size="14" />
        <div class="grow stack-sm">
          <span>Restoring <strong>{{ restoreFile.name }}</strong> replaces <strong>everything</strong> here with the backup, including the admin password saved in it.</span>
          <div class="row tight">
            <button type="button" class="btn sm" :disabled="restoreBusy" @click="restoreFile = null">Cancel</button>
            <button type="button" class="btn sm danger-solid" :disabled="restoreBusy" @click="restore">{{ restoreBusy ? 'Restoring…' : 'Replace everything' }}</button>
          </div>
        </div>
      </div>
    </section>

    <!-- CSV -->
    <section class="card section">
      <header class="sec-head">
        <span class="sec-icon"><Icon name="table" size="16" /></span>
        <div>
          <h2>Import &amp; export</h2>
          <p class="muted small">Spreadsheet (CSV) of all links. To import, use a <code>url</code> column, plus optional <code>title</code>, <code>slug</code> and <code>tags</code>.</p>
        </div>
      </header>
      <div class="row actions start">
        <button type="button" class="btn" @click="exportCsv"><Icon name="download" size="14" /> Export CSV</button>
        <div class="segmented" role="radiogroup" aria-label="Import as">
          <button type="button" :class="{ on: importKind === 'link' }" @click="importKind = 'link'">As short links</button>
          <button type="button" :class="{ on: importKind === 'qr' }" @click="importKind = 'qr'">As QR codes</button>
        </div>
        <label class="btn" :class="{ disabled: importBusy }">
          <Icon name="upload" size="14" /> {{ importBusy ? 'Importing…' : 'Import CSV…' }}
          <input type="file" accept=".csv,text/csv" hidden :disabled="importBusy" @change="importCsv" />
        </label>
      </div>
      <div v-if="importResult" class="current small">
        <span><strong>{{ importResult.created }}</strong> created<template v-if="importResult.skipped.length">, <strong>{{ importResult.skipped.length }}</strong> skipped</template>.</span>
        <ul v-if="importResult.skipped.length" class="skipped muted">
          <li v-for="s in importResult.skipped.slice(0, 20)" :key="s.row">Row {{ s.row }}: {{ s.error }}</li>
          <li v-if="importResult.skipped.length > 20">…and {{ importResult.skipped.length - 20 }} more</li>
        </ul>
      </div>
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
.actions.start { justify-content: flex-start; gap: 10px; }
.tight { gap: 8px; }
.nowrap { flex-wrap: nowrap; }
.sec-head code, .section p code { font-family: var(--mono); font-size: 0.75rem; }
.new-key {
  display: grid; gap: 8px; padding: 12px 14px; border-radius: 12px;
  background: var(--ok-soft); border: 1px solid color-mix(in srgb, var(--ok) 30%, transparent);
}
.key { padding: 7px 10px; border-radius: 8px; background: var(--card); border: 1px solid var(--border); font-size: 0.78rem; word-break: break-all; }
.key-list { display: grid; border: 1px solid var(--border); border-radius: 12px; }
.key-row { display: flex; align-items: center; gap: 10px; padding: 10px 14px; }
.key-row + .key-row { border-top: 1px solid var(--border); }
.stack-sm { display: grid; gap: 8px; }
.skipped { margin: 6px 0 0; padding-left: 18px; }
label.btn.disabled { opacity: 0.5; pointer-events: none; }
.hint { margin: 0; }
.hint code { font-family: var(--mono); font-size: 0.75rem; }
@media (max-width: 640px) {
  .section { padding: 18px 16px; }
  .two { grid-template-columns: 1fr; }
  .theme-grid { gap: 8px; }
  .swatch { height: 48px; }
}
</style>
