<script setup lang="ts">
import { onBeforeUnmount, reactive, ref, watch } from 'vue'

import { drawBurst, rippleFrom, scatterIngredients } from '@/app/layouts/pantry/pantry'

/**
 * The drawing behind the sign-in card: ingredients and kitchen tools
 * scattered over the table in bold, even lines, a new arrangement on every
 * visit. Once `shown`, they unfold from the middle of the screen, each growing
 * a little as it glides into place, and then each sways on its own rhythm.
 * A poke on one makes it jump, flash and burst, and pushes its neighbours
 * aside in a wave. While `leaving`, after a successful sign-in, they drift
 * apart from the middle and fade, in the same wave they arrived in. A visitor
 * who asked for reduced motion sees them still, and a poke only flashes. It
 * is decoration only, so assistive technology skips it. Its colours come from
 * the layout around it.
 */
const props = defineProps<{ shown: boolean; leaving?: boolean }>()

const WIDTH = 1440
const HEIGHT = 900
const POKE_MS = 700
const ingredients = scatterIngredients(Math.floor(Math.random() * 2 ** 32), WIDTH, HEIGHT)

// Set a frame after `shown`, so the drawings are on the page in their start
// positions first and the move into place plays as a transition.
const arrived = ref(false)
let frame = 0
watch(
  () => props.shown,
  (shown) => {
    if (!shown || arrived.value) return
    frame = requestAnimationFrame(() => {
      frame = requestAnimationFrame(() => (arrived.value = true))
    })
  },
  { immediate: true },
)

// The layer of each drawing that moves in the backdrop's units (the jump and
// the pushes) and the one that turns and squashes in the drawing's own box.
const nudges: (SVGGElement | null)[] = []
const pokes: (SVGGElement | null)[] = []
const flashing = reactive(new Set<number>())
const bursts = ref<{ id: number; x: number; y: number; scale: number; turn: number; path: string }[]>([])
let nextBurst = 0
const timers = new Set<number>()

function later(ms: number, run: () => void) {
  const timer = window.setTimeout(() => {
    timers.delete(timer)
    run()
  }, ms)
  timers.add(timer)
}

function still(): boolean {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
}

function poke(index: number) {
  const item = ingredients[index]
  if (!item || !arrived.value || props.leaving) return
  flashing.add(index)
  later(POKE_MS, () => flashing.delete(index))
  if (still() || typeof Element.prototype.animate !== 'function') return

  // Up and back down on the screen, whichever way the drawing is turned.
  nudges[index]?.animate(
    [
      { transform: 'translate(0, 0)' },
      { transform: 'translate(0, -16px)', offset: 0.35, easing: 'cubic-bezier(0.3, 0, 0.6, 1)' },
      { transform: 'translate(0, 2px)', offset: 0.72 },
      { transform: 'translate(0, 0)' },
    ],
    { duration: POKE_MS, easing: 'ease-out' },
  )
  // A turn and a swell in the air, a squash on landing.
  pokes[index]?.animate(
    [
      { transform: 'rotate(0) scale(1)' },
      { transform: 'rotate(-14deg) scale(1.2)', offset: 0.35 },
      { transform: 'rotate(5deg) scale(1.12, 0.9)', offset: 0.72 },
      { transform: 'rotate(0) scale(1)' },
    ],
    { duration: POKE_MS, easing: 'ease-out' },
  )
  for (const push of rippleFrom(ingredients, index)) {
    nudges[push.index]?.animate(
      [
        { transform: 'translate(0, 0)' },
        { transform: `translate(${push.dx}px, ${push.dy}px)`, offset: 0.3 },
        { transform: 'translate(0, 0)' },
      ],
      { duration: 650, delay: push.delay, easing: 'cubic-bezier(0.22, 1, 0.36, 1)' },
    )
  }
  const id = nextBurst++
  bursts.value.push({ id, x: item.x, y: item.y, scale: item.scale, turn: Math.random() * 360, path: drawBurst() })
  later(POKE_MS, () => (bursts.value = bursts.value.filter((burst) => burst.id !== id)))
}

onBeforeUnmount(() => {
  cancelAnimationFrame(frame)
  timers.forEach((timer) => window.clearTimeout(timer))
})
</script>

<template>
  <svg
    class="pantry-backdrop"
    :class="{ arrived, leaving }"
    :viewBox="`0 0 ${WIDTH} ${HEIGHT}`"
    preserveAspectRatio="xMidYMid slice"
    aria-hidden="true"
    data-testid="pantry-backdrop"
  >
    <g
      v-for="(item, index) in ingredients"
      :key="index"
      class="arrival"
      :style="{ '--from-x': `${item.fromX}px`, '--from-y': `${item.fromY}px`, '--arrival': `${item.arrival}s` }"
    >
      <g :ref="(element) => (nudges[index] = element as SVGGElement | null)">
        <g
          :class="['ingredient', { strong: item.strong, flashing: flashing.has(index) }]"
          :transform="`translate(${item.x} ${item.y}) rotate(${item.rotate}) scale(${item.scale}) translate(-50 -50)`"
        >
          <g :ref="(element) => (pokes[index] = element as SVGGElement | null)" class="poke">
            <g class="sway" :style="{ animationDelay: `${item.delay}s`, animationDuration: `${item.duration}s` }">
              <!-- The drawings are decoration hidden from assistive technology, so a poke is a pointer toy only. -->
              <!-- eslint-disable-next-line vuejs-accessibility/click-events-have-key-events, vuejs-accessibility/no-static-element-interactions -->
              <circle class="hit" cx="50" cy="50" r="46" data-testid="pantry-item" @click="poke(index)" />
              <path :d="item.path" />
              <path v-if="item.marks" class="marks" :d="item.marks" />
            </g>
          </g>
        </g>
      </g>
    </g>
    <g
      v-for="burst in bursts"
      :key="burst.id"
      class="burst"
      :transform="`translate(${burst.x} ${burst.y}) rotate(${burst.turn}) scale(${burst.scale})`"
    >
      <path :d="burst.path" />
    </g>
  </svg>
</template>

<style scoped lang="scss">
.pantry-backdrop {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  -webkit-tap-highlight-color: transparent;
}

// Until the backdrop has arrived every drawing waits a little nearer the
// middle and a little smaller, and then glides out and grows into place.
.arrival {
  transform-box: fill-box;
  transform-origin: center;
  opacity: 0;
  transform: translate(var(--from-x), var(--from-y)) scale(0.85);
  transition:
    opacity 0.9s ease-out,
    transform 1.4s cubic-bezier(0.22, 1, 0.36, 1);
  transition-delay: var(--arrival);

  .arrived & {
    opacity: 1;
    transform: none;
  }

  // Outwards by twice the way they came in, a touch larger, and faster.
  .arrived.leaving & {
    opacity: 0;
    transform: translate(calc(var(--from-x) * -2), calc(var(--from-y) * -2)) scale(1.1);
    transition:
      opacity 0.4s ease-in,
      transform 0.6s cubic-bezier(0.22, 1, 0.36, 1);
    transition-delay: calc(var(--arrival) * 0.3);
  }
}

.ingredient {
  fill: none;
  stroke: var(--auth-doodle);
  // Thick in the drawing's own box, since the drawings are scaled down to
  // about two thirds: on screen the line is as bold as a 3 px pen.
  stroke-width: 4.5;
  stroke-linecap: round;
  stroke-linejoin: round;
  transition: stroke 0.6s ease-out;

  &.strong {
    stroke: var(--auth-doodle-strong);
  }

  // A poked drawing lights up at once and fades back slowly.
  &.flashing {
    stroke: var(--auth-doodle-hit);
    transition-duration: 0.1s;
  }
}

// Brighter under the pointer, so the drawings invite a poke. A flashing
// drawing is left alone, so the flash shows under the pointer and does not
// wait for the pointer to leave.
@media (hover: hover) {
  .arrived:not(.leaving) .ingredient:not(.flashing):hover {
    stroke: var(--auth-doodle-strong);
    transition-duration: 0.15s;
  }
}

// The area a poke lands on: the whole round of the drawing, not only its
// thin lines, and only once the drawings are in place.
.hit {
  fill: none;
  stroke: none;
  cursor: pointer;

  .arrived:not(.leaving) & {
    pointer-events: all;
  }
}

.poke {
  transform-box: fill-box;
  transform-origin: center;
}

// A slow rock around the drawing's middle, a few degrees either way.
.sway {
  transform-box: fill-box;
  transform-origin: center;
  animation: sway ease-in-out infinite alternate;
}

// The marks flicker, as if the ingredient had only just landed there.
.marks {
  animation: flicker 1.6s ease-in-out infinite alternate;
}

// The marks all around a poked drawing fly out and fade.
.burst path {
  fill: none;
  stroke: var(--auth-doodle-hit);
  stroke-width: 4.5;
  stroke-linecap: round;
  transform-box: fill-box;
  transform-origin: center;
  animation: burst 0.6s cubic-bezier(0.22, 1, 0.36, 1) forwards;
}

@keyframes sway {
  from {
    transform: rotate(-4deg);
  }

  to {
    transform: rotate(4deg);
  }
}

@keyframes flicker {
  from {
    opacity: 0.35;
  }

  to {
    opacity: 1;
  }
}

@keyframes burst {
  from {
    opacity: 1;
    transform: scale(0.7);
  }

  to {
    opacity: 0;
    transform: scale(1.35);
  }
}

@media (prefers-reduced-motion: reduce) {
  .arrival,
  .arrived.leaving .arrival {
    transform: none;
    transition: opacity 0.9s ease-out;
  }

  .sway,
  .marks,
  .burst path {
    animation: none;
  }
}
</style>
