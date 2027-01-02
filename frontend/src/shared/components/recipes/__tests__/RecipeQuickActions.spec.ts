import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import OpenVue from 'openvue/config'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import { i18n } from '@/core/i18n'
import { useCurrentUserStore } from '@/core/stores/currentUserStore'
import type { MealPlanRequest } from '@/shared/api/recipeActions'
import RecipeQuickActions from '@/shared/components/recipes/RecipeQuickActions.vue'
import AddToListDialog from '@/shared/cookbook/AddToListDialog.vue'
import CookedDialog from '@/shared/cookbook/CookedDialog.vue'
import { isoDate } from '@/shared/cookbook/dates'
import MealPlanEntryDialog from '@/shared/cookbook/MealPlanEntryDialog.vue'
import type { RecipeSummaryResponse } from '@/shared/cookbook/types'

const listCookEventsOn = vi.fn<(day: string, userId: string) => Promise<unknown[]>>()
const planMeal = vi.fn<(body: MealPlanRequest) => Promise<unknown>>()
const toastSuccess = vi.fn<(summary: string) => void>()

vi.mock('@/core/composables/useAppToast', () => ({
  useAppToast: () => ({ success: (summary: string) => toastSuccess(summary), error: vi.fn<() => void>() }),
}))

vi.mock('@/shared/api/recipeActions', () => ({
  listCookEventsOn: (day: string, userId: string) => listCookEventsOn(day, userId),
  planMeal: (body: MealPlanRequest) => planMeal(body),
  listShoppingLists: () => Promise.resolve([]),
  getSubRecipeNeeds: () => Promise.resolve([]),
  addRecipeToList: vi.fn<() => void>(),
  logCookEvent: vi.fn<() => void>(),
}))

const today = isoDate(new Date())
const recipe = { id: 'r1', title: 'Gulasch', base_servings: 4 } as RecipeSummaryResponse

function event(recipeId: string, cookedOn: string) {
  return { id: `e-${recipeId}`, cooked_on: cookedOn, recipe: { id: recipeId, title: '' } }
}

async function open(signedIn = true) {
  setActivePinia(createPinia())
  if (signedIn) useCurrentUserStore().user = { id: 'me', is_systemuser: false, effective_permissions: [] } as never
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { render: () => null } },
      { path: '/recipes/:id/cook', name: 'recipe-cook', component: { render: () => null } },
    ],
  })
  await router.push('/')
  i18n.global.locale.value = 'enGB'
  const wrapper = mount(RecipeQuickActions, {
    global: { plugins: [router, i18n, OpenVue] },
    attachTo: document.body,
  })
  await flushPromises()
  return { wrapper, router }
}

describe('RecipeQuickActions', () => {
  beforeEach(() => {
    listCookEventsOn.mockResolvedValue([])
    planMeal.mockResolvedValue({})
  })
  afterEach(() => {
    vi.clearAllMocks()
    document.body.innerHTML = ''
  })

  it("reads the reader's meals of today, so their cards offer no second one", async () => {
    listCookEventsOn.mockResolvedValue([event('r1', today), event('r2', today)])
    const { wrapper } = await open()
    expect(listCookEventsOn).toHaveBeenCalledWith(today, 'me')
    expect(wrapper.emitted('update:cookedToday')).toEqual([[['r1', 'r2']]])
  })

  it('reads nothing while nobody is signed in', async () => {
    await open(false)
    expect(listCookEventsOn).not.toHaveBeenCalled()
  })

  it('opens cook mode and hands the favourite back to the page', async () => {
    const { wrapper, router } = await open()
    wrapper.vm.run('favourite', recipe)
    expect(wrapper.emitted('toggleFavourite')).toEqual([[recipe]])
    wrapper.vm.run('cook', recipe)
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/recipes/r1/cook')
  })

  it('opens the shopping list dialog with the recipe and its servings', async () => {
    const { wrapper } = await open()
    wrapper.vm.run('shoppingList', recipe)
    await flushPromises()
    const dialog = wrapper.findComponent(AddToListDialog)
    expect(dialog.props()).toMatchObject({ visible: true, recipeId: 'r1', servings: 4 })
  })

  it('plans the recipe through the meal dialog and says so', async () => {
    const { wrapper } = await open()
    wrapper.vm.run('mealPlan', recipe)
    await flushPromises()
    // The dialog fills its fields when its opening transition ends, which
    // jsdom never runs, so the spec reads what it was handed and answers for it.
    const dialog = wrapper.findComponent(MealPlanEntryDialog)
    expect(dialog.props()).toMatchObject({
      visible: true,
      date: today,
      mealSlot: 'dinner',
      editing: null,
      preset: { recipeId: 'r1', recipeTitle: 'Gulasch', servings: 4 },
    })
    const form = { plan_date: today, slot: 'dinner' as const, recipe_id: 'r1', title: 'Gulasch', servings: 4 }
    dialog.vm.$emit('submit', form)
    await flushPromises()
    expect(planMeal).toHaveBeenCalledWith(form)
    expect(toastSuccess).toHaveBeenCalledWith('Gulasch is on the meal plan.')
    expect(dialog.props('visible')).toBe(false)
  })

  it('logs the meal and marks the recipe cooked today', async () => {
    const { wrapper } = await open()
    wrapper.vm.run('cooked', recipe)
    await flushPromises()
    const dialog = wrapper.findComponent(CookedDialog)
    expect(dialog.props()).toMatchObject({ visible: true, recipeId: 'r1', servings: 4 })
    dialog.vm.$emit('logged', event('r1', today))
    await flushPromises()
    expect(wrapper.emitted('update:cookedToday')?.at(-1)).toEqual([['r1']])
  })

  it('leaves a meal logged for another day out of today', async () => {
    const { wrapper } = await open()
    wrapper.vm.run('cooked', recipe)
    wrapper.findComponent(CookedDialog).vm.$emit('logged', event('r1', '2020-01-01'))
    await flushPromises()
    // Only the read of today's meals on mounting set the list.
    expect(wrapper.emitted('update:cookedToday')).toEqual([[[]]])
  })
})
