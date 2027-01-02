/**
 * The calls behind what a reader does with a recipe wherever it shows, on its
 * own page or from a recipe card's menu: putting it on a shopping list,
 * planning it and logging it as cooked.
 */
import type { Schemas } from '@/core/api/generated'
import { webApi } from '@/core/api/webRequest'

export type CookEventResponse = Schemas['CookEventResponse']
export type MealPlanRequest = Schemas['MealPlanRequest']

export function listShoppingLists() {
  return webApi.get('/shopping-lists')
}

export function addRecipeToList(
  listId: string,
  recipeId: string,
  servings: number,
  boughtSubRecipeIds: string[],
) {
  return webApi.post('/shopping-lists/{list_id}/recipes', {
    path: { list_id: listId },
    body: { recipe_id: recipeId, servings, bought_sub_recipe_ids: boughtSubRecipeIds },
  })
}

/** The sub-recipes a recipe needs, read from its detail for the "I'll buy it" choice. */
export async function getSubRecipeNeeds(recipeId: string) {
  const recipe = await webApi.get('/recipes/{recipe_id}', { path: { recipe_id: recipeId } })
  return recipe.needs
}

export function logCookEvent(
  recipeId: string,
  cookedOn: string,
  servings: number,
  note: string,
  variationId: string | null = null,
) {
  return webApi.post('/cook-events', {
    body: { recipe_id: recipeId, variation_id: variationId, cooked_on: cookedOn, servings, note },
  })
}

/** One person's cook events of a single day. */
export function listCookEventsOn(day: string, userId: string) {
  return webApi.get('/cook-events', { query: { date_from: day, date_to: day, user_id: userId } })
}

export function planMeal(body: MealPlanRequest) {
  return webApi.post('/meal-plan', { body })
}
