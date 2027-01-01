<script setup lang="ts">
import { ref } from 'vue'
import { useResizeObserver } from '@vueuse/core'

import LegalLinks from '@/shared/components/legal/LegalLinks.vue'
import { useLoginEntrance } from '@/features/auth/composables/useLoginEntrance'
import { usePublicInfoStore } from '@/core/stores/publicInfoStore'
import { signInLeaving } from '@/core/auth/signInExit'

/**
 * The sign-in card: the frosted surface, the instance's name and a divider,
 * with the current sign-in step in the default slot and links below the card
 * in the `footer` slot, above the legal links. On a fresh page load the card
 * opens from around the loading screen's name (useLoginEntrance).
 */
const publicInfo = usePublicInfoStore()
const card = ref<HTMLElement | null>(null)
const brand = ref<HTMLElement | null>(null)
const divider = ref<HTMLElement | null>(null)
const body = ref<HTMLElement | null>(null)
const { entrance } = useLoginEntrance({ card, brand, divider, body })

// The card follows the height of its content with an animation instead of
// jumping to it. The first height is set as it is, since there is nothing to
// animate from.
const content = ref<HTMLElement | null>(null)
useResizeObserver(content, () => {
  if (!body.value || !content.value) return
  const room = parseFloat(getComputedStyle(body.value).paddingTop) * 2
  body.value.style.height = `${content.value.offsetHeight + room}px`
})
</script>

<template>
  <div class="login-wrapper" :class="[`is-${entrance}`, { 'is-leaving': signInLeaving }]">
    <div ref="card" class="login-card">
      <div class="login-surface" />
      <span ref="brand" class="brand-name">{{ publicInfo.instanceName }}</span>
      <hr ref="divider" class="brand-divider" />
      <div ref="body" class="card-body">
        <div ref="content" class="card-content">
          <slot />
        </div>
      </div>
    </div>
    <div class="login-footer">
      <slot name="footer" />
      <LegalLinks class="login-legal" />
    </div>
  </div>
</template>

<style scoped lang="scss">
// This screen does not follow the app theme: it renders before a session
// exists, so there is no preference to read, and always shows the same dark
// card over the warm backdrop of AuthLayout.
.login-wrapper {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: var(--space-4);

  // Only backwards: an opacity animation that holds its last frame isolates
  // the card, and its blur would see nothing of the backdrop behind it.
  &.is-appear {
    animation: appear 0.7s cubic-bezier(0.22, 1, 0.36, 1) backwards;
  }
}

.login-card {
  position: relative;
  z-index: 0;
  width: min(22rem, 100%);
  padding: var(--space-6);
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
}

// The frosted surface lies on a layer of its own behind the content, so it can
// open while the content stays where it is. The entrance sets the insets.
.login-surface {
  position: absolute;
  inset: var(--inset-top, 0) 0 var(--inset-bottom, 0);
  z-index: -1;
  border-radius: 18px;
  background: var(--auth-card);
  backdrop-filter: blur(32px) saturate(1.6);
  box-shadow: var(--auth-card-shadow);
}

.brand-name {
  font-family: var(--font-brand);
  font-size: var(--font-size-4xl);
  // Set like the letters of the loading screen (public/intro.js), which this
  // name takes over from: one outline per letter, without the kerning and the
  // ligatures Lobster would otherwise apply.
  font-kerning: none;
  font-variant-ligatures: none;
  letter-spacing: 0.03em;
  text-align: center;
  color: var(--auth-ink);
}

.brand-divider {
  width: 100%;
  border: none;
  height: 1px;
  margin: 0;
  background: linear-gradient(90deg, transparent, var(--auth-line), transparent);
}

// Larger than its content on every side by the room the glow of a focused
// field and the shadow of the button need, so the clip never cuts them while
// the height animates. The negative margins keep the content in its place.
.card-body {
  box-sizing: border-box;
  margin: calc(var(--space-5) * -1);
  padding: var(--space-5);
  overflow: hidden;
  transition: height 0.35s cubic-bezier(0.22, 1, 0.36, 1);
}

.login-footer {
  display: flex;
  flex-direction: column;
  align-items: center;
}

.login-legal {
  margin-top: var(--space-3);

  :deep(a) {
    color: var(--auth-text-muted);
  }
}

// Until the card has landed only the loading screen's name is on show, and the
// divider waits until everything else is in.
.is-intro,
.is-seed,
.is-grow {
  .brand-name,
  .brand-divider {
    visibility: hidden;
  }

  .login-surface,
  .login-footer {
    opacity: 0;
  }
}

.is-intro .card-body,
.is-seed .card-body {
  opacity: 0;
}

// The form is uncovered as the card opens, and its parts fade in one after
// another. The slot holds the step, and the step holds the parts.
.is-grow,
.is-landed {
  .card-content > :deep(* > *) {
    animation: part-in 0.3s cubic-bezier(0.22, 1, 0.36, 1) both;
  }

  @for $i from 1 through 10 {
    .card-content > :deep(* > :nth-child(#{$i})) {
      animation-delay: #{0.04 + $i * 0.03}s;
    }
  }
}

// The surface comes in quickly, ahead of the slower backdrop, and the divider
// draws itself out from the middle.
.is-landed,
.is-done {
  .login-surface,
  .login-footer {
    animation: surface-in 0.15s ease-out backwards;
  }
}

.is-landed .brand-divider {
  animation: divider-in 0.35s cubic-bezier(0.22, 1, 0.36, 1) 0.1s backwards;
}

// After a successful sign-in the card lifts a little, grows a touch and
// fades with a soft blur, as if it breathed out.
.login-wrapper.is-leaving {
  opacity: 0;
  filter: blur(4px);
  transform: translateY(-10px) scale(1.03);
  transition:
    opacity 0.45s ease-in,
    filter 0.45s ease-in,
    transform 0.55s cubic-bezier(0.22, 1, 0.36, 1);
}

@media (prefers-reduced-motion: reduce) {
  .login-wrapper.is-appear {
    animation: none;
  }

  .card-body {
    transition: none;
  }
}

@keyframes surface-in {
  from {
    opacity: 0;
  }
}

@keyframes appear {
  from {
    opacity: 0;
    transform: translateY(20px) scale(0.98);
  }
}

@keyframes part-in {
  from {
    opacity: 0;
    transform: translateY(8px);
  }
}

@keyframes divider-in {
  from {
    opacity: 0;
    transform: scaleX(0.2);
  }
}
</style>
