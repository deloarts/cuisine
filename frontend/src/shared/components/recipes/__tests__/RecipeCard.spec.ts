import { flushPromises, mount } from '@vue/test-utils'
import OpenVue from 'openvue/config'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import type { Schemas } from '@/core/api/generated'
import { i18n } from '@/core/i18n'
import RecipeCard from '@/shared/components/recipes/RecipeCard.vue'
import { LONG_PRESS_MS } from '@/shared/components/recipes/recipeCardActions'

type RecipeSummary = Schemas['RecipeSummaryResponse']

function summary(overrides: Partial<RecipeSummary> = {}): RecipeSummary {
  return {
    id: 'r1',
    title: 'Coq au vin',
    titles: {},
    description: '',
    description_text: '',
    locale: 'en-GB',
    original_locale: 'en-GB',
    available_locales: ['en-GB'],
    status: 'published',
    visibility: 'instance',
    effective_visibility: 'instance',
    cover_image_id: null,
    base_servings: 4,
    prep_minutes: null,
    cook_minutes: null,
    rest_minutes: null,
    total_minutes: null,
    difficulty: 'easy',
    tags: [],
    allergens: [],
    diets: [],
    rating_average: null,
    rating_count: 0,
    is_favourite: false,
    has_warning: false,
    unsuitable_for_guests: false,
    season_months: [],
    in_season: false,
    missing_equipment: null,
    kitchen_ready: null,
    variation_count: 0,
    variation_fits_guests: false,
    variation_fits_diets: false,
    can_edit: false,
    owner: { id: 'u1', display_name: 'Anna Huber', avatar_id: null },
    created_via: 'web',
    last_cooked: null,
    created: '2026-11-20T10:00:00Z',
    changed: '2026-11-20T10:00:00Z',
    mirror: null,
    peer_capped: false,
    ...overrides,
  }
}

function mountCard(recipe: RecipeSummary) {
  i18n.global.locale.value = 'enGB'
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/recipes/:id', name: 'recipe', component: { template: '<div />' } }],
  })
  return mount(RecipeCard, { props: { recipe }, global: { plugins: [router, i18n, OpenVue] } })
}

describe('RecipeCard', () => {
  it('names the owner of a local recipe', () => {
    const wrapper = mountCard(summary())
    expect(wrapper.get('[data-testid="recipe-card-owner"]').text()).toContain('by Anna Huber')
    expect(wrapper.find('[data-testid="recipe-card-source"]').exists()).toBe(false)
  })

  it('names the author and instance of a mirror instead of a local owner', () => {
    const wrapper = mountCard(
      summary({ owner: null, mirror: { instance_name: 'Friends', author_name: 'Mia', author_avatar_id: null } }),
    )
    expect(wrapper.get('[data-testid="recipe-card-source"]').text()).toContain('by Mia · Friends')
    expect(wrapper.find('[data-testid="recipe-card-owner"]').exists()).toBe(false)
  })
})

async function mountWithMenu(recipe: RecipeSummary, props: { cookedToday?: boolean } = {}) {
  i18n.global.locale.value = 'enGB'
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'home', component: { template: '<div />' } },
      { path: '/recipes/:id', name: 'recipe', component: { template: '<div />' } },
    ],
  })
  await router.push('/')
  const wrapper = mount(RecipeCard, {
    props: { recipe, menu: true, ...props },
    global: { plugins: [router, i18n, OpenVue] },
    attachTo: document.body,
  })
  return { wrapper, router }
}

function cardLink(): HTMLElement {
  return document.body.querySelector<HTMLElement>('[data-testid="recipe-card-r1"]')!
}

function openMenu(): HTMLElement | null {
  return document.body.querySelector<HTMLElement>('[role="menubar"]')
}

function menuLabels(): string[] {
  return [...document.body.querySelectorAll('[role="menuitem"]')].map((i) => i.getAttribute('aria-label') ?? '')
}

function menuItem(label: string): HTMLElement {
  return document.body.querySelector<HTMLElement>(`[role="menuitem"][aria-label="${label}"]`)!
}

function touch(type: string, x = 10, y = 10): PointerEvent {
  return new PointerEvent(type, { bubbles: true, cancelable: true, pointerType: 'touch', clientX: x, clientY: y })
}

describe('RecipeCard menu', () => {
  afterEach(() => {
    vi.useRealTimers()
    document.body.innerHTML = ''
  })

  it('offers no menu without the menu prop and leaves the browser its own', async () => {
    const wrapper = mountCard(summary())
    const event = new MouseEvent('contextmenu', { bubbles: true, cancelable: true })
    wrapper.get('[data-testid="recipe-card-r1"]').element.dispatchEvent(event)
    await flushPromises()
    expect(event.defaultPrevented).toBe(false)
    expect(openMenu()).toBeNull()
  })

  it('opens the quick actions on a right click and emits the chosen one with the recipe', async () => {
    const recipe = summary()
    const { wrapper } = await mountWithMenu(recipe)
    const event = new MouseEvent('contextmenu', { bubbles: true, cancelable: true })
    cardLink().dispatchEvent(event)
    await flushPromises()
    expect(event.defaultPrevented).toBe(true)
    expect(menuLabels()).toEqual([
      'Cook now',
      'Add to shopping list',
      'Add to meal plan',
      'Add to favourites',
      'I cooked it',
    ])
    menuItem('Add to meal plan').querySelector<HTMLElement>('a, div')!.click()
    await flushPromises()
    expect(wrapper.emitted('action')).toEqual([['mealPlan', recipe]])
  })

  it('offers to remove a favourite and no second meal on the same day', async () => {
    await mountWithMenu(summary({ is_favourite: true }), { cookedToday: true })
    cardLink().dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true }))
    await flushPromises()
    expect(menuLabels()).toContain('Remove from favourites')
    expect(menuItem('Cooked today').getAttribute('aria-disabled')).toBe('true')
  })

  it('opens the menu on a long press without opening the recipe', async () => {
    vi.useFakeTimers()
    const { router } = await mountWithMenu(summary())
    const link = cardLink()
    link.dispatchEvent(touch('pointerdown'))
    vi.advanceTimersByTime(LONG_PRESS_MS)
    await flushPromises()
    expect(openMenu()).not.toBeNull()

    const end = new TouchEvent('touchend', { bubbles: true, cancelable: true })
    link.dispatchEvent(end)
    expect(end.defaultPrevented).toBe(true)
    // Android also sends its link menu event; the card keeps it away.
    const native = new MouseEvent('contextmenu', { bubbles: true, cancelable: true })
    link.dispatchEvent(native)
    expect(native.defaultPrevented).toBe(true)
    link.click()
    await flushPromises()
    expect(router.currentRoute.value.name).toBe('home')
  })

  it('still opens the recipe on a short tap', async () => {
    vi.useFakeTimers()
    const { router } = await mountWithMenu(summary())
    const link = cardLink()
    link.dispatchEvent(touch('pointerdown'))
    vi.advanceTimersByTime(LONG_PRESS_MS / 2)
    link.dispatchEvent(touch('pointerup'))
    const end = new TouchEvent('touchend', { bubbles: true, cancelable: true })
    link.dispatchEvent(end)
    link.click()
    vi.advanceTimersByTime(LONG_PRESS_MS)
    await flushPromises()
    expect(end.defaultPrevented).toBe(false)
    expect(openMenu()).toBeNull()
    expect(router.currentRoute.value.name).toBe('recipe')
  })

  it('takes a finger that moves away as scrolling, not as a long press', async () => {
    vi.useFakeTimers()
    await mountWithMenu(summary())
    const link = cardLink()
    link.dispatchEvent(touch('pointerdown', 10, 10))
    link.dispatchEvent(touch('pointermove', 10, 40))
    vi.advanceTimersByTime(LONG_PRESS_MS)
    await flushPromises()
    expect(openMenu()).toBeNull()
  })
})
