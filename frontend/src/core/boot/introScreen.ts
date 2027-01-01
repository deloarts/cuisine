import { readonly, ref } from 'vue'

import { safeStorage } from '@/core/utils/safeStorage'

/**
 * Ends the loading screen that public/intro.js puts up before the app has
 * loaded. Every page fades it out once it is on screen (`dismissIntro`), and
 * the sign-in card takes its name over instead (`takeIntroName`).
 */

// Read by public/intro.js before the app has loaded.
const STORAGE_KEY = 'intro'
/** The fade in index.html, with a little room. */
const FADE_MS = 250
/** The longest the sign-in card waits for the name to finish writing. */
const WRITE_TIMEOUT_MS = 1500

function introElement(): HTMLElement | null {
  return document.querySelector<HTMLElement>('app-intro')
}

export function introShowing(): boolean {
  return introElement() !== null
}

const backdropShown = ref(!introShowing())

/**
 * Whether the backdrop of the sign-in screen may show. On a fresh page load it
 * waits until the sign-in card has opened, and comes in with its surface.
 */
export const signInBackdropShown = readonly(backdropShown)

export function showSignInBackdrop(): void {
  backdropShown.value = true
}

/** Remembers how the next visit's loading screen looks and which name it writes. */
export function rememberIntro(onSignInPage: boolean, name?: string): void {
  const theme = document.documentElement.classList.contains('p-dark') ? 'dark' : 'light'
  safeStorage.set(STORAGE_KEY, JSON.stringify({ look: onSignInPage ? 'login' : theme, name }))
}

/** Fades the loading screen out. */
export function dismissIntro(): void {
  const intro = introElement()
  if (!intro) return
  intro.classList.add('leaving')
  window.setTimeout(() => intro.remove(), FADE_MS)
}

/** Resolves once every letter is written. */
async function nameWritten(word: Element): Promise<void> {
  const letters = word.getAnimations?.({ subtree: true }) ?? []
  const written = Promise.allSettled(letters.map((animation) => animation.finished))
  const timeout = new Promise((resolve) => window.setTimeout(resolve, WRITE_TIMEOUT_MS))
  await Promise.race([written, timeout])
}

export interface IntroName {
  /** Where the name stands, before it moves. */
  rect: DOMRect
  /** Clears everything around the name: the background and the loading bar. */
  clear(): void
  /** Moves the name by `x` and `y` pixels and scales it around its middle. */
  place(x: number, y: number, scale: number): void
  /** Takes the loading screen off the page. */
  remove(): void
}

/**
 * Waits until the name is written and hands it to the sign-in card, whose own
 * name is `target`. Where the two would not match, the loading screen fades
 * out instead and the answer is null: another name, a name over several lines
 * or without outlines, or a person who wants less motion.
 */
export async function takeIntroName(target: HTMLElement, name: string): Promise<IntroName | null> {
  const intro = introElement()
  const word = intro?.querySelector<SVGElement>('svg.intro-word')
  const bar = intro?.querySelector<HTMLElement>('.intro-bar')
  if (word) await nameWritten(word)

  const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  const oneLine = target.getBoundingClientRect().height < parseFloat(getComputedStyle(target).fontSize) * 2
  if (!intro || !word?.animate || !bar || still || !oneLine || intro.dataset.name !== name) {
    dismissIntro()
    return null
  }

  return {
    rect: word.getBoundingClientRect(),
    clear() {
      intro.classList.add('landing')
      bar.animate([{ opacity: getComputedStyle(bar).opacity }, { opacity: 0 }], {
        duration: 200,
        easing: 'ease-out',
        fill: 'forwards',
      })
    },
    place(x, y, scale) {
      word.style.transform = `translate(${x}px, ${y}px) scale(${scale})`
    },
    remove() {
      intro.remove()
    },
  }
}
