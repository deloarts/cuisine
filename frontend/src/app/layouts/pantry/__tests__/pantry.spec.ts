import { describe, expect, it } from 'vitest'

import { INGREDIENTS } from '@/app/layouts/pantry/ingredients'
import { rippleFrom, scatterIngredients } from '@/app/layouts/pantry/pantry'
import { TOOLS } from '@/app/layouts/pantry/tools'

describe('the ingredients behind the sign-in card', () => {
  it('lays out the same table for the same seed and another one for another seed', () => {
    const table = scatterIngredients(7, 1440, 900)

    expect(scatterIngredients(7, 1440, 900)).toEqual(table)
    expect(scatterIngredients(8, 1440, 900)).not.toEqual(table)
  })

  it('covers the whole backdrop, up to and over its edges', () => {
    const table = scatterIngredients(42, 1440, 900)

    expect(Math.min(...table.map((item) => item.x))).toBeLessThan(60)
    expect(Math.max(...table.map((item) => item.x))).toBeGreaterThan(1380)
    expect(Math.min(...table.map((item) => item.y))).toBeLessThan(120)
    expect(Math.max(...table.map((item) => item.y))).toBeGreaterThan(840)
  })

  it('shows every ingredient and tool before it repeats one', () => {
    const drawings = INGREDIENTS.length + TOOLS.length
    const table = scatterIngredients(3, 1440, 900)
    const first = table.slice(0, drawings).map((item) => item.name)

    expect(new Set(first).size).toBe(drawings)
  })

  it('lets the drawings near the middle arrive first, each from a little nearer the middle', () => {
    const table = scatterIngredients(5, 1440, 900)
    const distance = (item: (typeof table)[number]) => Math.hypot(item.x - 720, item.y - 450)
    const sorted = [...table].sort((a, b) => distance(a) - distance(b))

    expect(sorted[0]!.arrival).toBeLessThan(sorted.at(-1)!.arrival)
    for (const item of table) {
      // The start offset points at the middle and covers only part of the way.
      expect(Math.sign(item.fromX)).toBe(Math.sign(720 - item.x) || 0)
      expect(Math.hypot(item.fromX, item.fromY)).toBeLessThan(distance(item) * 0.2)
    }
  })

  it('keeps every drawing upright enough and within its size range', () => {
    for (const item of scatterIngredients(99, 1440, 900)) {
      expect(Math.abs(item.rotate)).toBeLessThanOrEqual(35)
      expect(item.scale).toBeGreaterThanOrEqual(0.5)
      expect(item.scale).toBeLessThanOrEqual(0.75)
    }
  })
})

describe('poking a drawing', () => {
  const table = scatterIngredients(11, 1440, 900)
  const middle = table.reduce((best, item, index) =>
    Math.hypot(item.x - 720, item.y - 450) < Math.hypot(table[best]!.x - 720, table[best]!.y - 450) ? index : best, 0)

  it('pushes only the neighbours within reach, never the drawing itself', () => {
    const pushes = rippleFrom(table, middle)
    const poked = table[middle]!

    expect(pushes.length).toBeGreaterThan(0)
    expect(pushes.some((push) => push.index === middle)).toBe(false)
    for (const push of pushes) {
      const item = table[push.index]!
      expect(Math.hypot(item.x - poked.x, item.y - poked.y)).toBeLessThan(260)
    }
  })

  it('pushes away from the poke, the nearer the harder and the sooner', () => {
    const poked = table[middle]!
    const pushes = rippleFrom(table, middle)
    const distance = (push: (typeof pushes)[number]) =>
      Math.hypot(table[push.index]!.x - poked.x, table[push.index]!.y - poked.y)
    const sorted = [...pushes].sort((a, b) => distance(a) - distance(b))
    const nearest = sorted[0]!
    const farthest = sorted.at(-1)!

    expect(Math.hypot(nearest.dx, nearest.dy)).toBeGreaterThan(Math.hypot(farthest.dx, farthest.dy))
    expect(nearest.delay).toBeLessThan(farthest.delay)
    for (const push of pushes) {
      const item = table[push.index]!
      // Pointing from the poked drawing towards the pushed one.
      expect(push.dx * (item.x - poked.x) + push.dy * (item.y - poked.y)).toBeGreaterThan(0)
    }
  })

  it('has nothing to push for a drawing that is not on the table', () => {
    expect(rippleFrom(table, table.length)).toEqual([])
  })
})
