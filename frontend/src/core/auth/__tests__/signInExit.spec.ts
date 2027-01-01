import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { playSignInExit, resetSignInExit, signInLeaving } from '@/core/auth/signInExit'

const original = Element.prototype.animate

function motion(reduced: boolean) {
  vi.stubGlobal('matchMedia', () => ({ matches: reduced }))
}

describe('the farewell after signing in', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    resetSignInExit()
    // jsdom has no Web Animations API; the browsers that play it do.
    Element.prototype.animate = vi.fn<typeof Element.prototype.animate>()
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
    Element.prototype.animate = original
  })

  it('plays, and lets the app in only once the card and the backdrop have gone', async () => {
    motion(false)
    let done = false
    void playSignInExit().then(() => (done = true))

    expect(signInLeaving.value).toBe(true)
    await vi.advanceTimersByTimeAsync(300)
    expect(done).toBe(false)
    await vi.advanceTimersByTimeAsync(300)
    expect(done).toBe(true)
  })

  it('goes straight on for a visitor who asked for reduced motion', async () => {
    motion(true)
    await playSignInExit()

    expect(signInLeaving.value).toBe(false)
  })

  it('goes straight on in a browser without the Web Animations API', async () => {
    motion(false)
    Element.prototype.animate = undefined as unknown as typeof Element.prototype.animate
    await playSignInExit()

    expect(signInLeaving.value).toBe(false)
  })

  it('is at rest again once reset, for the next sign-in screen', async () => {
    motion(false)
    void playSignInExit()
    resetSignInExit()

    expect(signInLeaving.value).toBe(false)
  })
})
