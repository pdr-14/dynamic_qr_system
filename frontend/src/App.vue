<script setup>
import { useRouter } from 'vue-router'
import { auth } from './api'
import { toasts } from './toast'
import Icon from './components/Icon.vue'
import { watch } from 'vue'
import { loadServerInfo, serverInfo } from './server'

const router = useRouter()

// Re-check how the server is reached whenever someone signs in.
watch(() => auth.token, (t) => t && loadServerInfo(true), { immediate: true })

function logout() {
  auth.clear()
  router.push({ name: 'login' })
}
</script>

<template>
  <header v-if="auth.token" class="topbar">
    <div class="container bar">
      <RouterLink :to="{ name: 'qr' }" class="brand">
        <img :src="'favicon.svg'" alt="" width="26" height="26" />
        <span>Dynamic QR</span>
      </RouterLink>
      <nav class="nav">
        <RouterLink :to="{ name: 'qr' }" class="nav-item" :class="{ on: $route.meta.section === 'qr' }">
          <Icon name="qr" size="15" /> <span>QR Codes</span>
        </RouterLink>
        <RouterLink :to="{ name: 'links' }" class="nav-item" :class="{ on: $route.meta.section === 'links' }">
          <Icon name="link" size="15" /> <span>Short Links</span>
        </RouterLink>
      </nav>
      <span class="grow" />
      <a class="btn ghost sm hide-xs" href="api/docs" target="_blank" rel="noopener" title="API docs"><Icon name="code" size="14" /><span class="hide-xs">API</span></a>
      <RouterLink :to="{ name: 'settings' }" class="btn ghost icon" :class="{ on: $route.meta.section === 'settings' }" title="Settings" aria-label="Settings"><Icon name="settings" size="15" /></RouterLink>
      <button class="btn ghost sm" title="Log out" @click="logout"><Icon name="logout" size="14" /><span class="hide-xs">Log out</span></button>
    </div>
  </header>

  <div v-if="auth.token && serverInfo?.exposes_server_address && $route.name !== 'settings'" class="exposure" role="alert">
    <div class="container exposure-inner">
      <Icon name="alert" size="15" />
      <span>
        Short links and QR codes currently use <strong class="mono">{{ serverInfo.base_url }}</strong>.
        Anyone who scans them sees this address, and the codes break if it changes.
        Set your domain before printing.
      </span>
      <RouterLink :to="{ name: 'settings' }" class="btn sm fix">Set address</RouterLink>
    </div>
  </div>

  <main class="container page">
    <RouterView />
  </main>

  <div class="toasts" aria-live="polite">
    <div v-for="t in toasts" :key="t.id" class="toast" :class="{ err: t.kind === 'err' }">
      <Icon :name="t.kind === 'err' ? 'x' : 'check'" size="14" /> {{ t.message }}
    </div>
  </div>
</template>

<style scoped>
.topbar {
  position: sticky; top: 0; z-index: 20;
  background: color-mix(in srgb, var(--bg) 82%, transparent);
  backdrop-filter: saturate(1.4) blur(10px);
  border-bottom: 1px solid var(--border);
}
.bar { display: flex; align-items: center; gap: 20px; height: 56px; }
.brand { display: inline-flex; align-items: center; gap: 10px; font-weight: 600; letter-spacing: -0.01em; }
.nav { display: flex; gap: 2px; }
.nav-item {
  display: inline-flex; align-items: center; gap: 7px; height: 32px; padding: 0 12px;
  border-radius: var(--pill); color: var(--muted); font-weight: 500; font-size: 0.8125rem; white-space: nowrap;
}
.nav-item:hover { color: var(--text); background: var(--hover); }
.nav-item.on { color: var(--text); background: var(--soft); box-shadow: inset 0 0 0 1px var(--border); }
.exposure { background: color-mix(in srgb, var(--warn) 12%, var(--bg)); border-bottom: 1px solid color-mix(in srgb, var(--warn) 30%, transparent); color: var(--text); }
.exposure-inner { display: flex; gap: 10px; align-items: flex-start; padding-top: 10px; padding-bottom: 10px; font-size: 0.8125rem; }
.exposure-inner svg { color: var(--warn); margin-top: 2px; flex: none; }
.exposure strong { font-weight: 500; word-break: break-all; }
.exposure-inner span { flex: 1; min-width: 0; }
.exposure .fix { flex: none; margin: -4px 0; }
.btn.icon.on { background: var(--soft); box-shadow: inset 0 0 0 1px var(--border); }
.page { padding-top: 28px; padding-bottom: 72px; }
@media (max-width: 640px) {
  .bar { gap: 10px; }
  .brand span, .hide-xs { display: none; }
  .nav-item { padding: 0 10px; }
}
</style>
