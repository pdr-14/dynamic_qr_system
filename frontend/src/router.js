import { createRouter, createWebHashHistory } from 'vue-router'
import { auth } from './api'
import LoginView from './views/LoginView.vue'
import QrCodesView from './views/QrCodesView.vue'
import ShortLinksView from './views/ShortLinksView.vue'
import LinkDetailView from './views/LinkDetailView.vue'
import SettingsView from './views/SettingsView.vue'

// Hash history keeps every real path free for short links (/abc123).
const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/login', name: 'login', component: LoginView },
    { path: '/', redirect: '/qr' },
    { path: '/qr', name: 'qr', component: QrCodesView, meta: { section: 'qr' } },
    { path: '/qr/:id', name: 'qr-detail', component: LinkDetailView, props: true, meta: { section: 'qr' } },
    { path: '/links', name: 'links', component: ShortLinksView, meta: { section: 'links' } },
    { path: '/links/:id', name: 'link-detail', component: LinkDetailView, props: true, meta: { section: 'links' } },
    { path: '/settings', name: 'settings', component: SettingsView, meta: { section: 'settings' } },
    { path: '/:pathMatch(.*)*', redirect: '/qr' },
  ],
})

router.beforeEach((to) => {
  if (to.name !== 'login' && !auth.token) return { name: 'login' }
  if (to.name === 'login' && auth.token) return { name: 'qr' }
})

export default router
