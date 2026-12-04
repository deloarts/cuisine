import type { Router } from 'vue-router'
import type { RegisterSWOptions } from 'vite-plugin-pwa/types'

import { safeStorage } from '@/core/utils/safeStorage'

/** The shape of `registerSW` from `virtual:pwa-register`, passed in so specs can fake it. */
export type RegisterSW = (options: RegisterSWOptions) => (reloadPage?: boolean) => Promise<void>

const PRELOAD_RELOAD_KEY = 'cuisine.preloadReloadAt'
// A chunk that is still missing right after a reload is a broken deploy, not
// a stale page, so the app reloads at most once in this window.
const PRELOAD_RELOAD_PAUSE_MS = 10_000

/**
 * Keeps an open app on the release the server ships.
 *
 * The service worker installs a new release in the background and keeps it
 * waiting, so the page that is open never runs a mix of two releases. The
 * next completed navigation activates the waiting worker, which reloads the
 * page at the address just opened. A page that was left open, as an
 * installed app on a phone usually is, asks for a new release whenever it
 * comes back to the foreground. A lazily loaded chunk that is no longer on
 * the server means the page is older than the server, so it reloads.
 */
export function installAppUpdates(router: Router, registerSW: RegisterSW): void {
  let updateReady = false
  const activateUpdate = registerSW({
    immediate: true,
    onNeedRefresh() {
      updateReady = true
    },
    onRegisteredSW(_url, registration) {
      if (!registration) return
      document.addEventListener('visibilitychange', () => {
        if (document.visibilityState !== 'visible') return
        // Offline or a server that is restarting; the next return tries again.
        registration.update().catch(() => undefined)
      })
    },
  })

  router.afterEach((_to, _from, failure) => {
    if (failure || !updateReady) return
    updateReady = false
    void activateUpdate()
  })

  window.addEventListener('vite:preloadError', (event) => {
    const last = Number(safeStorage.get(PRELOAD_RELOAD_KEY) ?? 0)
    if (Date.now() - last < PRELOAD_RELOAD_PAUSE_MS) return
    safeStorage.set(PRELOAD_RELOAD_KEY, String(Date.now()))
    event.preventDefault()
    window.location.reload()
  })
}
