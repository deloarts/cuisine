import { describe, expect, it } from 'vitest'

import { countsAsOneBatch } from '@/features/recipes/utils/subRecipeYield'
import type { UnitResponse } from '@/shared/cookbook/types'

const unit = (id: string, kind: string, toBase: number | null) =>
  ({ id, code: id, kind, to_base: toBase }) as UnitResponse
const units = [
  unit('g', 'mass', 1),
  unit('kg', 'mass', 1000),
  unit('ml', 'volume', 1),
  unit('pc', 'count', null),
]
const none = { amount: null, unit_id: null }

describe('countsAsOneBatch', () => {
  it.each([
    ['a weight without a yield', { amount: 400, unit_id: 'g' }, none, true],
    ['a weight against a volume yield', { amount: 400, unit_id: 'g' }, { amount: 500, unit_id: 'ml' }, true],
    ['a weight in the yield unit', { amount: 400, unit_id: 'g' }, { amount: 800, unit_id: 'g' }, false],
    ['a weight that converts to the yield unit', { amount: 400, unit_id: 'g' }, { amount: 0.8, unit_id: 'kg' }, false],
    ['servings', { amount: 4, unit_id: null }, none, false],
    ['pieces', { amount: 4, unit_id: 'pc' }, none, false],
    ['no amount', { amount: null, unit_id: 'g' }, none, false],
  ])('%s', (_name, line, made, expected) => {
    expect(countsAsOneBatch(line, made, units)).toBe(expected)
  })
})
