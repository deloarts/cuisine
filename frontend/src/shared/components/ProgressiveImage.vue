<script lang="ts">
// Originals this page has already shown. The browser keeps them in its
// memory cache, so a later component showing one skips the preview and
// shows the original at once.
const shownOriginals = new Set<string>()
</script>

<script setup lang="ts">
/**
 * A stored photo that appears without a pop. It shows the 480 px thumbnail
 * at once, and with `full` it then loads the original and fades it in over
 * the blurred thumbnail. The original only starts once the thumbnail has
 * loaded or failed, so the two never compete for a slow host's bandwidth,
 * and the thumbnail, which has the photo's proportions, holds the space
 * until the original arrives. An original that fails leaves the thumbnail,
 * sharp. Without `full` only the thumbnail loads, with a short fade in;
 * the public pages use this with their own thumbnail route in `src`, so
 * they never request the original.
 *
 * The image sizes itself like a plain `img` of full width: a `max-height`
 * on it crops the photo to cover. With `fill` it fills its container
 * instead, such as a cover with a fixed aspect ratio.
 */
import { computed, nextTick, ref, watch } from 'vue'

import { imageUrl } from '@/shared/components/recipes/recipeImage'

type LoadState = 'idle' | 'pending' | 'loaded' | 'failed'

const props = withDefaults(
  defineProps<{
    fileId: string
    /** Loads the original after the thumbnail. */
    full?: boolean
    /** The thumbnail's URL, when it is not the file's own route. */
    src?: string
    alt?: string
    lazy?: boolean
    /** Fills the container, cropping the photo to cover it. */
    fill?: boolean
  }>(),
  { full: false, src: undefined, alt: '', lazy: false, fill: false },
)

const previewUrl = computed(() => props.src ?? imageUrl(props.fileId))
const fullUrl = computed(() => (props.full ? imageUrl(props.fileId, 'original') : null))

const preview = ref<LoadState>('pending')
const original = ref<LoadState>('idle')
// A cached image appears without a fade.
const previewFade = ref(true)
const fullFade = ref(true)
// The thumbnail leaves once the original covers it.
const previewGone = ref(false)

const previewEl = ref<HTMLImageElement | null>(null)
const fullEl = ref<HTMLImageElement | null>(null)

const blurred = computed(() => props.full && original.value !== 'failed')

function isCached(element: HTMLImageElement | null): boolean {
  return element !== null && element.complete && element.naturalWidth > 0
}

function reducedMotion(): boolean {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
}

function reset() {
  const cached = fullUrl.value !== null && shownOriginals.has(fullUrl.value)
  preview.value = 'pending'
  original.value = cached ? 'pending' : 'idle'
  previewFade.value = true
  fullFade.value = !cached
  previewGone.value = cached
  void nextTick(checkCache)
}

// An image in the memory cache is complete as soon as it is created, before
// its load event arrives; showing it at once avoids a needless fade.
function checkCache() {
  if (preview.value === 'pending' && isCached(previewEl.value)) {
    previewFade.value = false
    onPreviewDone('loaded')
  }
  if (original.value === 'pending' && isCached(fullEl.value)) {
    fullFade.value = false
    onFullLoad()
  }
}

function onPreviewDone(state: 'loaded' | 'failed') {
  if (preview.value !== 'pending') return
  preview.value = state
  if (fullUrl.value !== null && original.value === 'idle') {
    original.value = 'pending'
    void nextTick(checkCache)
  }
}

function onFullLoad() {
  if (original.value !== 'pending') return
  original.value = 'loaded'
  if (fullUrl.value !== null) shownOriginals.add(fullUrl.value)
  if (!fullFade.value || reducedMotion()) previewGone.value = true
}

// A cached original that fails after all brings the thumbnail back.
function onFullError() {
  if (original.value !== 'pending') return
  original.value = 'failed'
  previewGone.value = false
}

function onFadeEnd() {
  if (original.value === 'loaded') previewGone.value = true
}

watch([previewUrl, fullUrl], reset, { immediate: true })
</script>

<template>
  <span class="progressive-image" :class="{ 'progressive-image--fill': fill }">
    <img
      v-if="!previewGone && preview !== 'failed'"
      ref="previewEl"
      :key="previewUrl"
      :src="previewUrl"
      :alt="alt"
      :aria-hidden="original === 'loaded' || undefined"
      :loading="lazy ? 'lazy' : undefined"
      class="progressive-image-preview"
      :class="{
        'progressive-image-preview--blur': blurred,
        'progressive-image-preview--hidden': !full && preview === 'pending',
        'progressive-image-preview--fade': !full && previewFade,
      }"
      data-testid="progressive-image-preview"
      @load="onPreviewDone('loaded')"
      @error="onPreviewDone('failed')"
    />
    <img
      v-if="fullUrl && (original === 'pending' || original === 'loaded')"
      ref="fullEl"
      :key="fullUrl"
      :src="fullUrl"
      :alt="alt"
      :loading="lazy ? 'lazy' : undefined"
      class="progressive-image-full"
      :class="{
        'progressive-image-full--shown': original === 'loaded',
        'progressive-image-full--fade': fullFade,
      }"
      data-testid="progressive-image-full"
      @load="onFullLoad"
      @error="onFullError"
      @transitionend="onFadeEnd"
    />
  </span>
</template>

<style scoped lang="scss">
// Both images share one grid cell, so the original lies exactly over the
// thumbnail and the frame clips the blur's soft edges.
.progressive-image {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  overflow: hidden;

  > img {
    grid-area: 1 / 1;
    display: block;
    width: 100%;
    height: auto;
    max-height: inherit;
    object-fit: cover;
  }
}

// Out of the flow, the images cannot stretch a container with a fixed
// aspect ratio past it.
.progressive-image--fill {
  position: relative;
  display: block;
  width: 100%;
  height: 100%;

  > img {
    position: absolute;
    inset: 0;
    height: 100%;
  }
}

// The slight scale pushes the blur's transparent rim out of the frame.
.progressive-image-preview--blur {
  filter: blur(8px);
  transform: scale(1.05);
}

.progressive-image-preview--hidden {
  opacity: 0;
}

.progressive-image-preview--fade {
  transition: opacity 0.2s ease;
}

.progressive-image-full {
  opacity: 0;
}

.progressive-image-full--shown {
  opacity: 1;
}

.progressive-image-full--fade {
  transition: opacity 0.3s ease;
}

@media (prefers-reduced-motion: reduce) {
  .progressive-image > img {
    transition: none;
  }
}

// Paper shows each image in its final state: a sharp thumbnail until the
// original has loaded, never a blur or a half faded photo.
@media print {
  .progressive-image > img {
    transition: none;
  }

  .progressive-image-preview--blur {
    filter: none;
    transform: none;
  }
}
</style>
