import { readFileSync } from 'node:fs'

import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'

import { dismissIntro, introShowing, rememberIntro, takeIntroName } from '@/core/boot/introScreen'

/** Runs public/intro.js the way index.html does, and puts the element on the page. */
function openPage(name: string): HTMLElement {
  document.body.innerHTML = `<app-intro name="${name}"></app-intro>`
  return document.querySelector<HTMLElement>('app-intro')!
}

describe('the loading screen', () => {
  beforeAll(() => {
    vi.stubGlobal('matchMedia', () => ({ matches: false }))
    localStorage.setItem('intro', JSON.stringify({ look: 'dark', name: 'Our kitchen' }))
    // The script reads what the last visit stored once, as it loads.
    new Function(readFileSync('public/intro.js', 'utf8'))()
  })
  beforeEach(() => {
    vi.useFakeTimers()
  })
  afterEach(() => {
    vi.useRealTimers()
    document.body.innerHTML = ''
  })

  it('opens in the look and with the name of the last visit', () => {
    const intro = openPage('Default')

    expect(document.documentElement.dataset.intro).toBe('dark')
    expect(intro.getAttribute('aria-label')).toBe('Our kitchen')
    // One outline for each letter, none for the space.
    expect(intro.querySelectorAll('svg path')).toHaveLength(10)
    expect(intro.querySelector('.intro-bar')).not.toBeNull()
  })

  it('leaves the page once it has faded out', () => {
    const intro = openPage('Default')

    dismissIntro()
    expect(intro.classList).toContain('leaving')
    vi.advanceTimersByTime(300)
    expect(introShowing()).toBe(false)
  })

  it('fades out instead of handing its name to a card with another one', async () => {
    openPage('Default')

    const taken = takeIntroName(document.body, 'Renamed')
    await vi.runAllTimersAsync()

    expect(await taken).toBeNull()
    expect(introShowing()).toBe(false)
  })

  it('remembers the look and the name for the next visit', () => {
    rememberIntro(true, 'Renamed')
    expect(JSON.parse(localStorage.getItem('intro')!)).toEqual({ look: 'login', name: 'Renamed' })

    rememberIntro(false, 'Renamed')
    expect(JSON.parse(localStorage.getItem('intro')!).look).toBe('light')
  })
})
