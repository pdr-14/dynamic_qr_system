<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, auth } from '../api'

const router = useRouter()
const password = ref('')
const error = ref('')
const busy = ref(false)

async function submit() {
  error.value = ''
  busy.value = true
  try {
    const { token } = await api('login', { method: 'POST', body: { password: password.value } })
    auth.set(token)
    router.push({ name: 'qr' })
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="wrap">
    <div class="box">
      <div class="brand">
        <img :src="'favicon.svg'" alt="" width="40" height="40" />
        <h1>Dynamic QR</h1>
        <p class="muted">Sign in to manage your QR codes and short links.</p>
      </div>
      <form class="card stack" @submit.prevent="submit">
        <label class="field">
          Admin password
          <input v-model="password" type="password" autocomplete="current-password" autofocus required />
        </label>
        <p v-if="error" class="error">{{ error }}</p>
        <button class="btn primary full" :disabled="busy || !password">{{ busy ? 'Signing in…' : 'Sign in' }}</button>
      </form>
      <p class="muted small foot">Self-hosted · open source</p>
    </div>
  </div>
</template>

<style scoped>
.wrap { min-height: 80vh; display: grid; place-items: center; }
.box { width: min(360px, 100%); display: grid; gap: 20px; }
.brand { display: grid; justify-items: center; gap: 8px; text-align: center; }
.brand h1 { font-size: 1.35rem; margin-top: 6px; }
.brand p { margin: 0; }
.card { padding: 24px; }
.full { width: 100%; height: 38px; }
.foot { text-align: center; margin: 0; }
</style>
