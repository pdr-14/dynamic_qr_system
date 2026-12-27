<script setup>
import { computed, ref } from 'vue'
import { api, auth } from '../api'
import { toast } from '../toast'
import Modal from './Modal.vue'

const emit = defineEmits(['close'])
const MIN = 8

const current = ref('')
const next = ref('')
const confirm = ref('')
const busy = ref(false)
const error = ref('')

const problem = computed(() => {
  if (next.value && next.value.length < MIN) return `Use at least ${MIN} characters.`
  if (confirm.value && confirm.value !== next.value) return 'The new passwords do not match.'
  return ''
})
const canSubmit = computed(() => current.value && next.value.length >= MIN && next.value === confirm.value && !busy.value)

async function submit() {
  if (!canSubmit.value) return
  busy.value = true
  error.value = ''
  try {
    const { token } = await api('password', {
      method: 'POST',
      body: { current_password: current.value, new_password: next.value },
    })
    auth.set(token)
    toast('Password changed. Other sessions were signed out.')
    emit('close')
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Modal title="Change password" width="400px" @close="emit('close')">
    <form id="pw-form" class="stack" @submit.prevent="submit">
      <label class="field">
        Current password
        <input v-model="current" type="password" autocomplete="current-password" required autofocus />
      </label>
      <label class="field">
        New password
        <input v-model="next" type="password" autocomplete="new-password" :minlength="MIN" required />
      </label>
      <label class="field">
        Confirm new password
        <input v-model="confirm" type="password" autocomplete="new-password" required />
      </label>
      <p v-if="error" class="error">{{ error }}</p>
      <p v-else-if="problem" class="warn">{{ problem }}</p>
      <p class="muted small note">
        Every other signed-in browser will be logged out. Forgot it? Run
        <code>python main.py --reset-password</code> on the server.
      </p>
    </form>
    <template #footer>
      <button class="btn" type="button" @click="emit('close')">Cancel</button>
      <button class="btn primary" type="submit" form="pw-form" :disabled="!canSubmit">
        {{ busy ? 'Saving…' : 'Change password' }}
      </button>
    </template>
  </Modal>
</template>

<style scoped>
.note { margin: 0; }
.note code { font-family: var(--mono); font-size: 0.75rem; }
</style>
