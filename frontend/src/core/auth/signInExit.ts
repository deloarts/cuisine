import { readonly, ref } from 'vue'

/**
 * The short farewell of the sign-in screen after a successful sign-in: the
 * card breathes out, the drawings behind it drift apart and the glow blooms,
 * and then the screen fades away over the app (App.vue). The sign-in view
 * plays it before it navigates, and the parts of the screen follow
 * `signInLeaving`.
 */

/** How long the card and the backdrop take before the app is shown. */
const EXIT_MS = 550
/** How long the sign-in screen then takes to fade away over the app. */
export const SIGN_IN_FADE_MS = 400

const leaving = ref(false)

/** Whether the sign-in screen is saying goodbye. */
export const signInLeaving = readonly(leaving)

/**
 * Whether the farewell plays at all: not for a visitor who asked for reduced
 * motion, and not in a browser without the Web Animations API, which also
 * fades the screen away.
 */
export function signInExitPlays(): boolean {
  const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  return !still && typeof Element.prototype.animate === 'function'
}

/** Starts the farewell and resolves once the app may be shown. */
export async function playSignInExit(): Promise<void> {
  if (!signInExitPlays()) return
  leaving.value = true
  await new Promise<void>((resolve) => window.setTimeout(resolve, EXIT_MS))
}

/** Puts the sign-in screen back at rest, for the next time it is shown. */
export function resetSignInExit(): void {
  leaving.value = false
}
