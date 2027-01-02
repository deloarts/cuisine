import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'

import ProgressiveImage from '@/shared/components/ProgressiveImage.vue'

// Originals a component has shown are remembered for the whole page, so
// every test uses its own file ids.
let counter = 0
function nextId(): string {
  counter += 1
  return `file-${counter}`
}

const preview = (wrapper: VueWrapper) => wrapper.find('[data-testid="progressive-image-preview"]')
const full = (wrapper: VueWrapper) => wrapper.find('[data-testid="progressive-image-full"]')

// jsdom never loads an image; a cached one is complete with a size as soon
// as it is created.
function cacheImages(match: (src: string) => boolean) {
  vi.spyOn(HTMLImageElement.prototype, 'complete', 'get').mockImplementation(function (this: HTMLImageElement) {
    return match(this.getAttribute('src') ?? '')
  })
  vi.spyOn(HTMLImageElement.prototype, 'naturalWidth', 'get').mockImplementation(function (this: HTMLImageElement) {
    return match(this.getAttribute('src') ?? '') ? 480 : 0
  })
}

describe('ProgressiveImage', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('loads the original only after the thumbnail, then fades it in and drops the thumbnail', async () => {
    const id = nextId()
    const wrapper = mount(ProgressiveImage, { props: { fileId: id, full: true } })
    await flushPromises()

    expect(preview(wrapper).attributes('src')).toContain(`/files/${id}/content?variant=thumbnail`)
    expect(preview(wrapper).classes()).toContain('progressive-image-preview--blur')
    expect(full(wrapper).exists()).toBe(false)

    await preview(wrapper).trigger('load')
    await flushPromises()
    expect(full(wrapper).attributes('src')).toContain(`/files/${id}/content?variant=original`)
    expect(full(wrapper).classes()).not.toContain('progressive-image-full--shown')

    await full(wrapper).trigger('load')
    expect(full(wrapper).classes()).toContain('progressive-image-full--shown')
    expect(full(wrapper).classes()).toContain('progressive-image-full--fade')
    // The thumbnail stays under the original until the fade is done.
    expect(preview(wrapper).exists()).toBe(true)

    await full(wrapper).trigger('transitionend')
    expect(preview(wrapper).exists()).toBe(false)
  })

  it('still loads the original when the thumbnail fails', async () => {
    const wrapper = mount(ProgressiveImage, { props: { fileId: nextId(), full: true } })
    await preview(wrapper).trigger('error')
    await flushPromises()
    expect(preview(wrapper).exists()).toBe(false)
    expect(full(wrapper).exists()).toBe(true)
  })

  it('keeps lazy loading on both images', async () => {
    const wrapper = mount(ProgressiveImage, { props: { fileId: nextId(), full: true, lazy: true } })
    expect(preview(wrapper).attributes('loading')).toBe('lazy')
    await preview(wrapper).trigger('load')
    await flushPromises()
    expect(full(wrapper).attributes('loading')).toBe('lazy')
  })

  it('shows an original it has shown before at once, without the thumbnail', async () => {
    const id = nextId()
    const first = mount(ProgressiveImage, { props: { fileId: id, full: true } })
    await preview(first).trigger('load')
    await flushPromises()
    await full(first).trigger('load')
    first.unmount()

    const wrapper = mount(ProgressiveImage, { props: { fileId: id, full: true } })
    await flushPromises()
    expect(preview(wrapper).exists()).toBe(false)
    expect(full(wrapper).classes()).not.toContain('progressive-image-full--fade')
    await full(wrapper).trigger('load')
    expect(full(wrapper).classes()).toContain('progressive-image-full--shown')
  })

  it('shows an original from the browser cache without a fade', async () => {
    cacheImages(() => true)
    const wrapper = mount(ProgressiveImage, { props: { fileId: nextId(), full: true } })
    await flushPromises()
    expect(full(wrapper).classes()).toContain('progressive-image-full--shown')
    expect(full(wrapper).classes()).not.toContain('progressive-image-full--fade')
    expect(preview(wrapper).exists()).toBe(false)
  })

  it('keeps a sharp thumbnail when the original fails', async () => {
    const wrapper = mount(ProgressiveImage, { props: { fileId: nextId(), full: true } })
    await preview(wrapper).trigger('load')
    await flushPromises()
    await full(wrapper).trigger('error')

    expect(full(wrapper).exists()).toBe(false)
    expect(preview(wrapper).exists()).toBe(true)
    expect(preview(wrapper).classes()).not.toContain('progressive-image-preview--blur')
  })

  it('starts again with the new thumbnail when the file changes', async () => {
    const wrapper = mount(ProgressiveImage, { props: { fileId: nextId(), full: true } })
    await preview(wrapper).trigger('load')
    await flushPromises()
    await full(wrapper).trigger('load')
    await full(wrapper).trigger('transitionend')
    expect(preview(wrapper).exists()).toBe(false)

    const id = nextId()
    await wrapper.setProps({ fileId: id })
    await flushPromises()
    expect(preview(wrapper).attributes('src')).toContain(`/files/${id}/content?variant=thumbnail`)
    expect(preview(wrapper).classes()).toContain('progressive-image-preview--blur')
    expect(full(wrapper).exists()).toBe(false)
  })

  it('swaps without waiting for a fade when the reader prefers reduced motion', async () => {
    vi.mocked(window.matchMedia).mockImplementationOnce(
      (query: string) => ({ matches: query.includes('reduced-motion'), media: query }) as unknown as MediaQueryList,
    )
    const wrapper = mount(ProgressiveImage, { props: { fileId: nextId(), full: true } })
    await preview(wrapper).trigger('load')
    await flushPromises()
    await full(wrapper).trigger('load')
    expect(preview(wrapper).exists()).toBe(false)
  })

  it('loads only the given thumbnail without full, fading it in', async () => {
    const wrapper = mount(ProgressiveImage, {
      props: { fileId: nextId(), src: '/public-image/r1/img1', alt: 'Gulasch' },
    })
    expect(preview(wrapper).attributes('src')).toBe('/public-image/r1/img1')
    expect(preview(wrapper).attributes('alt')).toBe('Gulasch')
    expect(preview(wrapper).classes()).toContain('progressive-image-preview--hidden')
    expect(preview(wrapper).classes()).not.toContain('progressive-image-preview--blur')

    await preview(wrapper).trigger('load')
    await flushPromises()
    expect(preview(wrapper).classes()).not.toContain('progressive-image-preview--hidden')
    expect(preview(wrapper).classes()).toContain('progressive-image-preview--fade')
    expect(wrapper.findAll('img')).toHaveLength(1)
  })

  it('shows a cached thumbnail without a fade', async () => {
    cacheImages(() => true)
    const wrapper = mount(ProgressiveImage, { props: { fileId: nextId() } })
    await flushPromises()
    expect(preview(wrapper).classes()).not.toContain('progressive-image-preview--hidden')
    expect(preview(wrapper).classes()).not.toContain('progressive-image-preview--fade')
  })
})
