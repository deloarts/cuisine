/**
 * What the editor needs to say whether a sub-recipe line's amount can be
 * turned into batches: the yield each linked recipe states. Yields are
 * fetched once per opened editor, since the cook may add one to the
 * sub-recipe and come back.
 */
import { reactive } from 'vue'

import { getSubRecipe } from '@/features/recipes/api/editorSupport'
import { countsAsOneBatch, type SubRecipeYield } from '@/features/recipes/utils/subRecipeYield'
import type { UnitResponse } from '@/shared/cookbook/types'

const known = reactive(new Map<string, SubRecipeYield>())
const loading = new Map<string, symbol>()

/** Starts loading a recipe's yield; a failed load leaves it unknown, so the line shows no warning. */
function load(id: string) {
  if (loading.has(id)) return
  const request = Symbol(id)
  loading.set(id, request)
  void getSubRecipe(id)
    .then((recipe) => {
      // An answer from before a reset may hold an outdated yield.
      if (loading.get(id) !== request) return
      known.set(id, { amount: recipe.yield_amount, unit_id: recipe.yield_unit?.id ?? null })
    })
    .catch(() => undefined)
}

export function useSubRecipeYields() {
  /** Whether the line counts as one whole batch whatever its amount says; asking starts the load. */
  function needsYield(
    line: { sub_recipe_id: string | null; amount: number | null; unit_id: string | null },
    units: readonly UnitResponse[],
  ): boolean {
    if (!line.sub_recipe_id) return false
    const found = known.get(line.sub_recipe_id)
    if (!found) {
      load(line.sub_recipe_id)
      return false
    }
    return countsAsOneBatch(line, found, units)
  }

  /** Forgets every yield, so an editor that opens reads them anew. */
  function reset() {
    known.clear()
    loading.clear()
  }

  return { needsYield, reset }
}
