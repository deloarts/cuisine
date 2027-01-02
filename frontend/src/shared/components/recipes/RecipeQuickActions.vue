<script setup lang="ts">
/**
 * Carries out the quick actions of the recipe cards on a page: cook mode,
 * the shopping list, the meal plan and "I cooked it", each through the
 * dialog the recipe page uses too. The favourite goes back to the page,
 * which keeps every copy of a card and its heart in step. The component
 * also reads which recipes the reader logged today, so their cards stop
 * offering "I cooked it".
 */
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import { useAppToast } from '@/core/composables/useAppToast'
import { useCurrentUserStore } from '@/core/stores/currentUserStore'
import { listCookEventsOn, planMeal, type CookEventResponse } from '@/shared/api/recipeActions'
import type { RecipeCardAction } from '@/shared/components/recipes/recipeCardActions'
import AddToListDialog from '@/shared/cookbook/AddToListDialog.vue'
import CookedDialog from '@/shared/cookbook/CookedDialog.vue'
import { isoDate } from '@/shared/cookbook/dates'
import MealPlanEntryDialog, { type EntryForm } from '@/shared/cookbook/MealPlanEntryDialog.vue'
import type { RecipeSummaryResponse } from '@/shared/cookbook/types'

/** The ids of the recipes the reader logged as cooked today. */
const cookedToday = defineModel<string[]>('cookedToday', { default: () => [] })
const emit = defineEmits<{ toggleFavourite: [recipe: RecipeSummaryResponse] }>()

const { t } = useI18n()
const router = useRouter()
const toast = useAppToast()
const currentUser = useCurrentUserStore()

const today = isoDate(new Date())
const recipe = ref<RecipeSummaryResponse | null>(null)
const listOpen = ref(false)
const cookedOpen = ref(false)
const planOpen = ref(false)
const planning = ref(false)

function run(action: RecipeCardAction, chosen: RecipeSummaryResponse) {
  if (action === 'favourite') {
    emit('toggleFavourite', chosen)
    return
  }
  if (action === 'cook') {
    void router.push({ name: 'recipe-cook', params: { id: chosen.id } })
    return
  }
  recipe.value = chosen
  if (action === 'shoppingList') listOpen.value = true
  else if (action === 'mealPlan') planOpen.value = true
  else cookedOpen.value = true
}

// Without a scope the backend plans into the household's plan for a member
// of a household, and into the personal plan for everyone else.
async function plan(form: EntryForm) {
  planning.value = true
  try {
    await planMeal(form)
    toast.success(t('recipes.card.menu.planned', { title: form.title }))
    planOpen.value = false
  } catch (err) {
    toast.error(err)
  } finally {
    planning.value = false
  }
}

function onCooked(event: CookEventResponse) {
  const id = event.recipe?.id
  if (id && event.cooked_on === today && !cookedToday.value.includes(id)) {
    cookedToday.value = [...cookedToday.value, id]
  }
}

// Only disables a menu entry, so a failed read leaves every entry offered and
// the cooked dialog still refuses a second meal on the same day.
async function loadCookedToday() {
  const userId = currentUser.user?.id
  if (!userId) return
  try {
    const events = await listCookEventsOn(today, userId)
    cookedToday.value = events.flatMap((e) => (e.recipe?.id ? [e.recipe.id] : []))
  } catch {
    // Nothing to show: the entries stay enabled.
  }
}

onMounted(() => void loadCookedToday())

defineExpose({ run })
</script>

<template>
  <AddToListDialog
    v-model:visible="listOpen"
    :recipe-id="recipe?.id ?? ''"
    :servings="recipe?.base_servings ?? 1"
  />
  <CookedDialog
    v-model:visible="cookedOpen"
    :recipe-id="recipe?.id ?? ''"
    :servings="recipe?.base_servings ?? 1"
    @logged="onCooked"
  />
  <MealPlanEntryDialog
    v-model:visible="planOpen"
    :date="today"
    meal-slot="dinner"
    :saving="planning"
    :editing="null"
    :preset="recipe ? { recipeId: recipe.id, recipeTitle: recipe.title, servings: recipe.base_servings } : null"
    @submit="plan"
  />
</template>
