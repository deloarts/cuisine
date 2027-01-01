<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'

import { scatterIngredients } from '@/app/layouts/pantry/pantry'

/**
 * The drawing behind the sign-in card: ingredients scattered over the table
 * in bold, even lines, a new arrangement on every visit. Once `shown`, they
 * unfold from the middle of the screen, each growing a little as it glides
 * into place, and then each sways on its own rhythm, unless the visitor asked
 * for reduced motion. It is decoration only, so assistive technology skips it.
 * Its colours come from the layout around it.
 */
const props = defineProps<{ shown: boolean }>()

const WIDTH = 1440
const HEIGHT = 900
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
onBeforeUnmount(() => cancelAnimationFrame(frame))
</script>

<template>
  <svg
    class="pantry-backdrop"
    :class="{ arrived }"
    :viewBox="`0 0 ${WIDTH} ${HEIGHT}`"
    preserveAspectRatio="xMidYMid slice"
    aria-hidden="true"
    data-testid="pantry-backdrop"
  >
    <g
      v-for="(item, index) in ingredients"
      :key="index"
      class="arrival"
      :style="{ '--from-x': `${item.fromX}px`, '--from-y': `${item.fromY}px`, transitionDelay: `${item.arrival}s` }"
    >
      <g
        :class="['ingredient', { strong: item.strong }]"
        :transform="`translate(${item.x} ${item.y}) rotate(${item.rotate}) scale(${item.scale}) translate(-50 -50)`"
      >
        <g class="sway" :style="{ animationDelay: `${item.delay}s`, animationDuration: `${item.duration}s` }">
          <path :d="item.path" />
          <path v-if="item.marks" class="marks" :d="item.marks" />
        </g>
      </g>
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

  .arrived & {
    opacity: 1;
    transform: none;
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

  &.strong {
    stroke: var(--auth-doodle-strong);
  }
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

@media (prefers-reduced-motion: reduce) {
  .arrival {
    transform: none;
    transition: opacity 0.9s ease-out;
  }

  .sway,
  .marks {
    animation: none;
  }
}
</style>
