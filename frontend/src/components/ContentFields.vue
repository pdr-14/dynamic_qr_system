<script setup>
// Form fields for the contact, Wi-Fi, phone, SMS and email types. v-model is the content object.
defineProps({ type: { type: String, required: true } })
const c = defineModel({ type: Object, required: true })
</script>

<template>
  <div class="content-fields">
    <template v-if="type === 'phone'">
      <label class="field">
        Phone number
        <input v-model="c.number" type="tel" inputmode="tel" placeholder="+1 555 123 4567" autocomplete="tel" />
      </label>
    </template>

    <template v-else-if="type === 'sms'">
      <label class="field">
        Phone number
        <input v-model="c.number" type="tel" inputmode="tel" placeholder="+1 555 123 4567" />
      </label>
      <label class="field">
        <span>Message <span class="hint">(optional, pre-filled)</span></span>
        <textarea v-model="c.message" rows="2" maxlength="500" placeholder="Table 4 would like the bill" />
      </label>
    </template>

    <template v-else-if="type === 'email'">
      <label class="field">
        Send to
        <input v-model="c.to" type="email" inputmode="email" autocapitalize="off" spellcheck="false" placeholder="hello@example.com" />
      </label>
      <label class="field">
        <span>Subject <span class="hint">(optional)</span></span>
        <input v-model="c.subject" type="text" maxlength="200" />
      </label>
      <label class="field">
        <span>Message <span class="hint">(optional)</span></span>
        <textarea v-model="c.body" rows="2" maxlength="1000" />
      </label>
    </template>

    <template v-else-if="type === 'wifi'">
      <label class="field">
        Network name (SSID)
        <input v-model="c.ssid" type="text" maxlength="32" autocapitalize="off" spellcheck="false" placeholder="Cafe Guest" />
      </label>
      <div class="two">
        <label class="field">
          Security
          <select v-model="c.security">
            <option value="WPA">WPA / WPA2 / WPA3</option>
            <option value="WEP">WEP</option>
            <option value="nopass">No password</option>
          </select>
        </label>
        <label v-if="c.security !== 'nopass'" class="field">
          Password
          <input v-model="c.password" type="text" maxlength="63" autocapitalize="off" autocomplete="off" spellcheck="false" class="mono" />
        </label>
      </div>
      <label class="row check small"><input v-model="c.hidden" type="checkbox" /> Hidden network</label>
    </template>

    <template v-else-if="type === 'vcard'">
      <div class="two">
        <label class="field">First name <input v-model="c.first_name" type="text" maxlength="60" autocomplete="given-name" /></label>
        <label class="field">Last name <input v-model="c.last_name" type="text" maxlength="60" autocomplete="family-name" /></label>
        <label class="field">Company <input v-model="c.org" type="text" maxlength="100" autocomplete="organization" /></label>
        <label class="field">Job title <input v-model="c.job_title" type="text" maxlength="100" /></label>
        <label class="field">Phone <input v-model="c.phone" type="tel" inputmode="tel" maxlength="40" /></label>
        <label class="field">Email <input v-model="c.email" type="email" inputmode="email" autocapitalize="off" maxlength="254" /></label>
      </div>
      <label class="field">Website <input v-model="c.website" type="text" inputmode="url" autocapitalize="off" spellcheck="false" placeholder="example.com" /></label>
      <label class="field">Address <input v-model="c.address" type="text" maxlength="300" /></label>
      <label class="field">Note <textarea v-model="c.note" rows="2" maxlength="500" /></label>
    </template>
  </div>
</template>

<style scoped>
.content-fields { display: grid; gap: 12px; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.check { gap: 8px; cursor: pointer; font-weight: 400; }
@media (max-width: 520px) { .two { grid-template-columns: 1fr; } }
</style>
