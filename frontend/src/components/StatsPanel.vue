<script setup>
import { computed, ref, watch } from 'vue'
import { api } from '../api'
import { toast } from '../toast'

const props = defineProps({ linkId: { type: Number, required: true } })
const days = ref(30)
const stats = ref(null)
const hover = ref(null)

async function load() {
  try {
    stats.value = await api(`links/${props.linkId}/stats?days=${days.value}`)
  } catch (e) {
    toast(e.message, 'err')
  }
}
watch(days, load, { immediate: true })

const chart = computed(() => {
  if (!stats.value) return null
  const data = stats.value.daily
  const max = Math.max(1, ...data.map((d) => d.count))
  const w = 100 / data.length
  return {
    max,
    bars: data.map((d, i) => ({
      ...d,
      x: i * w,
      w: Math.max(w - 0.6, 0.4),
      h: (d.count / max) * 100,
    })),
  }
})

const breakdowns = computed(() => {
  if (!stats.value) return []
  return [
    { title: 'Referrers', items: stats.value.referrers },
    { title: 'Devices', items: stats.value.devices },
    { title: 'Browsers', items: stats.value.browsers },
    { title: 'Operating systems', items: stats.value.os },
  ]
})

function pct(item, items) {
  const total = items.reduce((s, i) => s + i.count, 0) || 1
  return Math.round((item.count / total) * 100)
}
function fmtDay(day) {
  return new Date(day + 'T00:00:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}
</script>

<template>
  <div v-if="stats" class="stack">
    <section class="card stack">
      <div class="row">
        <div class="grow">
          <div class="big">{{ stats.period_total }}</div>
          <div class="muted small">clicks in the last {{ days }} days · {{ stats.total }} all time</div>
        </div>
        <div class="segmented">
          <button v-for="d in [7, 30, 90]" :key="d" :class="{ on: days === d }" @click="days = d">{{ d }}d</button>
        </div>
      </div>

      <div class="chart" @mouseleave="hover = null">
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label="Clicks per day">
          <defs>
            <linearGradient id="bar" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stop-color="var(--accent)" stop-opacity="0.75" />
              <stop offset="1" stop-color="var(--accent)" />
            </linearGradient>
          </defs>
          <rect
            v-for="b in chart.bars"
            :key="b.day"
            :x="b.x"
            :y="100 - Math.max(b.h, 0.8)"
            :width="b.w"
            :height="Math.max(b.h, 0.8)"
            :fill="b.count ? 'url(#bar)' : 'var(--border)'"
            :opacity="hover && hover.day !== b.day ? 0.45 : 1"
            @mouseenter="hover = b"
          />
        </svg>
        <div v-if="hover" class="tip">{{ fmtDay(hover.day) }} · <strong>{{ hover.count }}</strong> clicks</div>
      </div>
      <div class="row axis muted small">
        <span>{{ fmtDay(stats.daily[0].day) }}</span><span class="grow" /><span>Today</span>
      </div>
    </section>

    <div class="breakdowns">
      <section v-for="b in breakdowns" :key="b.title" class="card">
        <h3>{{ b.title }}</h3>
        <p v-if="!b.items.length" class="muted small">No data yet</p>
        <ul v-else>
          <li v-for="item in b.items" :key="item.label">
            <div class="row bar-label">
              <span class="grow truncate">{{ item.label }}</span>
              <span class="muted small">{{ item.count }}</span>
            </div>
            <div class="track"><div class="fill" :style="{ width: pct(item, b.items) + '%' }" /></div>
          </li>
        </ul>
      </section>
    </div>
    <p class="muted small">Bots and link-preview crawlers are not counted. IP addresses are not stored unless STORE_IP=true.</p>
  </div>
  <p v-else class="muted">Loading analytics…</p>
</template>

<style scoped>
.big { font-size: 2rem; font-weight: 800; letter-spacing: -0.03em; font-variant-numeric: tabular-nums; }
.chart { position: relative; height: 180px; }
.chart svg { width: 100%; height: 100%; display: block; }
.chart rect { transition: opacity 0.15s; }
.tip {
  position: absolute; top: 0; right: 0; padding: 4px 10px; border-radius: 8px;
  background: var(--text); color: var(--bg); font-size: 0.8rem;
}
.axis { margin-top: -6px; }
.breakdowns { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 12px; }
ul { list-style: none; padding: 0; margin: 12px 0 0; display: grid; gap: 10px; }
.bar-label { gap: 8px; flex-wrap: nowrap; font-size: 0.9rem; }
.track { height: 6px; border-radius: 99px; background: var(--soft); overflow: hidden; margin-top: 4px; }
.fill { height: 100%; background: var(--accent); border-radius: 99px; }
</style>
