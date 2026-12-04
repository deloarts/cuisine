import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import type { RegisterSWOptions } from 'vite-plugin-pwa/types'

import { installAppUpdates, type RegisterSW } from '@/core/pwa/appUpdate'

const Page = { template: '<div />' }

function makeRouter(): Router {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: Page },
      { path: '/recipes', component: Page },
      { path: '/blocked', component: Page, beforeEnter: () => false },
    ],
  })
}

function fakeRegister() {
  const activate = vi.fn<(reloadPage?: boolean) => Promise<void>>(async () => undefined)
  let options: RegisterSWOptions = {}
  const register: RegisterSW = (given) => {
    options = given
    return activate
  }
  return { register, activate, options: () => options }
}

function preloadError(): Event {
  const event = new Event('vite:preloadError', { cancelable: true })
  window.dispatchEvent(event)
  return event
}

describe('installAppUpdates', () => {
  const reload = vi.fn<() => void>()
  const originalLocation = window.location
  const listeners: [string, EventListenerOrEventListenerObject][] = []
  const addWindowListener = window.addEventListener.bind(window)
  const addDocumentListener = document.addEventListener.bind(document)

  beforeEach(() => {
    localStorage.clear()
    Object.defineProperty(window, 'location', {
      configurable: true,
      value: { ...originalLocation, reload },
    })
    // Every spec installs its own handlers, so they are removed afterwards.
    vi.spyOn(window, 'addEventListener').mockImplementation((type, listener, opts) => {
      listeners.push([type, listener])
      addWindowListener(type, listener, opts)
    })
    vi.spyOn(document, 'addEventListener').mockImplementation((type, listener, opts) => {
      listeners.push([type, listener])
      addDocumentListener(type, listener, opts)
    })
  })

  afterEach(() => {
    for (const [type, listener] of listeners.splice(0)) {
      window.removeEventListener(type, listener)
      document.removeEventListener(type, listener)
    }
    Object.defineProperty(window, 'location', { configurable: true, value: originalLocation })
  })

  it('activates a waiting release on the next completed navigation, once', async () => {
    const router = makeRouter()
    const sw = fakeRegister()
    installAppUpdates(router, sw.register)
    await router.push('/')
    expect(sw.activate).not.toHaveBeenCalled()

    sw.options().onNeedRefresh?.()
    await router.push('/recipes')
    expect(sw.activate).toHaveBeenCalledTimes(1)

    await router.push('/')
    expect(sw.activate).toHaveBeenCalledTimes(1)
  })

  it('keeps the release waiting while a navigation is refused', async () => {
    const router = makeRouter()
    const sw = fakeRegister()
    installAppUpdates(router, sw.register)
    await router.push('/')
    sw.options().onNeedRefresh?.()

    await router.push('/blocked')
    expect(sw.activate).not.toHaveBeenCalled()

    await router.push('/recipes')
    expect(sw.activate).toHaveBeenCalledTimes(1)
  })

  it('asks for a new release when the app comes back to the foreground', () => {
    const sw = fakeRegister()
    installAppUpdates(makeRouter(), sw.register)
    const update = vi.fn<() => Promise<void>>(async () => undefined)
    sw.options().onRegisteredSW?.('/sw.js', { update } as unknown as ServiceWorkerRegistration)

    const visibility = vi.spyOn(document, 'visibilityState', 'get')
    visibility.mockReturnValue('hidden')
    document.dispatchEvent(new Event('visibilitychange'))
    expect(update).not.toHaveBeenCalled()

    visibility.mockReturnValue('visible')
    document.dispatchEvent(new Event('visibilitychange'))
    expect(update).toHaveBeenCalledTimes(1)
  })

  it('reloads when a chunk is gone, but not twice in a row', () => {
    installAppUpdates(makeRouter(), fakeRegister().register)

    expect(preloadError().defaultPrevented).toBe(true)
    expect(reload).toHaveBeenCalledTimes(1)

    expect(preloadError().defaultPrevented).toBe(false)
    expect(reload).toHaveBeenCalledTimes(1)
  })
})
