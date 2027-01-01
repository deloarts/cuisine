import { nextTick, onBeforeUnmount, onMounted, ref, type Ref } from 'vue'
import { until } from '@vueuse/core'

import { introShowing, showSignInBackdrop, takeIntroName } from '@/core/boot/introScreen'
import { usePublicInfoStore } from '@/core/stores/publicInfoStore'

/**
 * How the sign-in card comes on screen.
 *
 * `appear` is the short entrance during a visit that is already running. On a
 * fresh page load the card starts as `intro`: laid out, so it can be measured,
 * but not on show while the loading screen writes the name. `seed` is the
 * pause in which the loading bar fades out. `grow` opens the card up and down
 * from around the name, which rides up with the top edge while the form is
 * uncovered below it. `landed` swaps in the card's own name on the same spot
 * and brings in the frosted surface and the backdrop, and `done` is at rest.
 */
export type LoginEntrance = 'appear' | 'intro' | 'seed' | 'grow' | 'landed' | 'done'

const SEED_MS = 120
const GROW_MS = 450
/** How long the form and the divider still move after the card has landed. */
const SETTLE_MS = 500
/** The longest the card waits to learn the instance's name. */
const NAME_TIMEOUT_MS = 2000
/** How far the edges that uncover the form fade, rather than cut. */
const SOFT_EDGE_PX = 24

export interface LoginEntranceElements {
  card: Ref<HTMLElement | null>
  /** The card's own name, where the loading screen's name lands. */
  brand: Ref<HTMLElement | null>
  divider: Ref<HTMLElement | null>
  /** The content below the divider, uncovered as the card grows. */
  body: Ref<HTMLElement | null>
}

const wait = (ms: number) => new Promise<void>((resolve) => window.setTimeout(resolve, ms))

// Slow at both ends, so the card starts without a jolt and settles without a bump.
const easeInOutCubic = (p: number) => (p < 0.5 ? 4 * p ** 3 : 1 - (2 - 2 * p) ** 3 / 2)

/** Calls `frame` with the eased progress on every animation frame for `ms`. */
function animate(ms: number, frame: (progress: number) => void): Promise<void> {
  return new Promise((resolve) => {
    let start: number | null = null
    const step = (now: number) => {
      start ??= now
      const share = Math.min(1, (now - start) / ms)
      frame(easeInOutCubic(share))
      if (share < 1) requestAnimationFrame(step)
      else resolve()
    }
    requestAnimationFrame(step)
  })
}

const middle = (box: DOMRect) => box.top + box.height / 2

export function useLoginEntrance(elements: LoginEntranceElements) {
  const publicInfo = usePublicInfoStore()
  const entrance = ref<LoginEntrance>(introShowing() ? 'intro' : 'appear')
  let settled: number | undefined

  async function growFromIntro(): Promise<void> {
    // The loading screen may have written a name of the instance's own, which
    // the card only knows once the public info has arrived.
    await until(() => publicInfo.info).toBeTruthy({ timeout: NAME_TIMEOUT_MS })
    const card = elements.card.value
    const brand = elements.brand.value
    const divider = elements.divider.value
    const body = elements.body.value
    const intro = brand && (await takeIntroName(brand, publicInfo.instanceName))
    if (!intro || !card || !divider || !body) {
      entrance.value = 'appear'
      showSignInBackdrop()
      return
    }

    // Closed, the card is as wide as in the end, with the same room above the
    // name as in the end and as much below it.
    const start = intro.rect
    const room = middle(brand.getBoundingClientRect()) - card.getBoundingClientRect().top
    const closedTop = middle(start) - room
    const closedBottom = middle(start) + room
    const scale = parseFloat(getComputedStyle(brand).fontSize) / start.height

    // Places everything between closed (0) and open (1). The open card is
    // measured on every frame, since its height can still change.
    const place = (progress: number) => {
      const box = card.getBoundingClientRect()
      const slot = brand.getBoundingClientRect()
      const line = divider.getBoundingClientRect()
      const content = body.getBoundingClientRect()
      const top = (closedTop - box.top) * (1 - progress)
      const bottom = (box.bottom - closedBottom) * (1 - progress)
      card.style.setProperty('--inset-top', `${top}px`)
      card.style.setProperty('--inset-bottom', `${bottom}px`)

      const x = slot.left + slot.width / 2 - (start.left + start.width / 2)
      intro.place(x * progress, middle(slot) + top - middle(start), 1 + (scale - 1) * progress)

      // The form shows between the line the divider will take and the bottom
      // edge. Both edges are soft and end in the empty space around the form,
      // so taking the mask off at the end changes nothing.
      const from = line.bottom + top - content.top
      const to = box.bottom - bottom - content.top
      body.style.maskImage =
        `linear-gradient(to bottom, transparent ${from - SOFT_EDGE_PX}px, #000 ${from}px, ` +
        `#000 ${to - SOFT_EDGE_PX}px, transparent ${to}px)`
    }

    place(0)
    intro.clear()
    entrance.value = 'seed'
    await wait(SEED_MS)
    entrance.value = 'grow'
    await animate(GROW_MS, place)

    // The card's own name shows in the same frame the other one goes.
    entrance.value = 'landed'
    await nextTick()
    intro.remove()
    card.style.removeProperty('--inset-top')
    card.style.removeProperty('--inset-bottom')
    body.style.removeProperty('mask-image')
    showSignInBackdrop()
    settled = window.setTimeout(() => (entrance.value = 'done'), SETTLE_MS)
  }

  onMounted(() => {
    if (entrance.value === 'intro') void growFromIntro()
    else showSignInBackdrop()
  })
  onBeforeUnmount(() => {
    window.clearTimeout(settled)
    showSignInBackdrop()
  })

  return { entrance }
}
