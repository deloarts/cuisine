/**
 * Whether the backend can turn a sub-recipe line's amount into batches. It
 * follows `sub_recipes.sub_recipe_factor`: a weight or volume needs a yield
 * of the same kind, while an amount without a unit or in another unit counts
 * servings.
 */
import type { UnitResponse } from '@/shared/cookbook/types'

export interface SubRecipeYield {
  amount: number | null
  unit_id: string | null
}

/** True for a weight or volume the yield cannot measure, which counts as one whole batch. */
export function countsAsOneBatch(
  line: { amount: number | null; unit_id: string | null },
  made: SubRecipeYield,
  units: readonly UnitResponse[],
): boolean {
  if (line.amount === null || line.unit_id === null) return false
  const unit = units.find((u) => u.id === line.unit_id)
  if (!unit || (unit.kind !== 'mass' && unit.kind !== 'volume')) return false
  if (!made.amount || made.unit_id === null) return true
  if (made.unit_id === line.unit_id) return false
  const yieldUnit = units.find((u) => u.id === made.unit_id)
  return !(yieldUnit && yieldUnit.kind === unit.kind && unit.to_base && yieldUnit.to_base)
}
