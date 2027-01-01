import { INGREDIENTS, type Drawing } from '@/app/layouts/pantry/ingredients'
import { TOOLS } from '@/app/layouts/pantry/tools'

/**
 * Scatters the drawings of ingredients and kitchen tools over the sign-in
 * backdrop. The layout comes
 * from a seed, so the same seed always gives the same table and every visit
 * can have a new one without anything being downloaded.
 */
export interface PlacedIngredient {
  name: string
  path: string
  /** The middle of the drawing, in units of the backdrop. */
  x: number
  y: number
  /** In degrees. */
  rotate: number
  /** The drawing's size against its box of 100 units. */
  scale: number
  /** Drawn in the stronger colour, so the table does not look flat. */
  strong: boolean
  /** Short marks radiating from one side, as if the ingredient just landed, as path data in the drawing's box. */
  marks: string
  /** When its sway starts and how long one sway takes, in seconds. */
  delay: number
  duration: number
  /** Where it starts when the backdrop comes in, as an offset towards the middle, in units of the backdrop. */
  fromX: number
  fromY: number
  /** How long after the backdrop comes in it sets off, in seconds: the nearer the middle, the sooner. */
  arrival: number
}

// The room every drawing gets, before it is nudged off its spot. Every other
// row is shifted by half a cell, so the drawings do not line up in columns.
const CELL_WIDTH = 110
const CELL_HEIGHT = 100
const NUDGE = 0.2
const MAX_TURN = 35
const MIN_SCALE = 0.5
const MAX_SCALE = 0.75
const STRONG_SHARE = 0.25
const MARKED_SHARE = 0.35
// On arrival every drawing starts this share of its distance nearer the
// middle, and the one farthest out sets off this many seconds after the first.
const ARRIVAL_PULL = 0.12
const ARRIVAL_SPREAD = 0.7

/** A small seeded random generator (mulberry32), giving numbers from 0 to 1. */
function randomFrom(seed: number): () => number {
  let state = seed >>> 0
  return () => {
    state = (state + 0x6d2b79f5) >>> 0
    let mixed = Math.imul(state ^ (state >>> 15), state | 1)
    mixed ^= mixed + Math.imul(mixed ^ (mixed >>> 7), mixed | 61)
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296
  }
}

/**
 * Three to five short strokes around a spot on the drawing's edge, fanning
 * out over a quarter of a turn.
 */
function drawMarks(random: () => number): string {
  const count = 3 + Math.floor(random() * 3)
  const middle = random() * Math.PI * 2
  const spread = Math.PI / 2
  let path = ''
  for (let index = 0; index < count; index++) {
    const angle = middle - spread / 2 + (spread * index) / (count - 1)
    const inner = 56 + random() * 4
    const outer = inner + 8 + random() * 5
    const x1 = 50 + Math.cos(angle) * inner
    const y1 = 50 + Math.sin(angle) * inner
    const x2 = 50 + Math.cos(angle) * outer
    const y2 = 50 + Math.sin(angle) * outer
    path += `M${x1.toFixed(1)} ${y1.toFixed(1)}L${x2.toFixed(1)} ${y2.toFixed(1)}`
  }
  return path
}

/** Fills a backdrop of `width` by `height` units with ingredients, overlapping its edges. */
export function scatterIngredients(seed: number, width: number, height: number): PlacedIngredient[] {
  const random = randomFrom(seed)
  const placed: PlacedIngredient[] = []
  // Dealt from a shuffled deck, so every drawing shows before any repeats.
  let deck: Drawing[] = []
  const deal = () => {
    if (deck.length === 0) {
      deck = [...INGREDIENTS, ...TOOLS]
      for (let index = deck.length - 1; index > 0; index--) {
        const other = Math.floor(random() * (index + 1))
        ;[deck[index], deck[other]] = [deck[other]!, deck[index]!]
      }
    }
    return deck.pop()!
  }

  const middleX = width / 2
  const middleY = height / 2
  const farthest = Math.hypot(middleX, middleY)
  const rows = Math.ceil(height / CELL_HEIGHT) + 1
  const columns = Math.ceil(width / CELL_WIDTH) + 1
  for (let row = 0; row < rows; row++) {
    const shift = row % 2 === 0 ? 0 : CELL_WIDTH / 2
    for (let column = 0; column < columns; column++) {
      const ingredient = deal()
      const x = column * CELL_WIDTH + shift + (random() - 0.5) * 2 * NUDGE * CELL_WIDTH
      const y = row * CELL_HEIGHT + CELL_HEIGHT / 2 + (random() - 0.5) * 2 * NUDGE * CELL_HEIGHT
      placed.push({
        name: ingredient.name,
        path: ingredient.path,
        x,
        y,
        rotate: (random() - 0.5) * 2 * MAX_TURN,
        scale: MIN_SCALE + random() * (MAX_SCALE - MIN_SCALE),
        strong: random() < STRONG_SHARE,
        marks: random() < MARKED_SHARE ? drawMarks(random) : '',
        delay: -random() * 10,
        duration: 6 + random() * 5,
        fromX: (middleX - x) * ARRIVAL_PULL,
        fromY: (middleY - y) * ARRIVAL_PULL,
        arrival: Math.min(1, Math.hypot(x - middleX, y - middleY) / farthest) * ARRIVAL_SPREAD,
      })
    }
  }
  return placed
}

/** How far a poke reaches, and how far it pushes the nearest neighbour, in units of the backdrop. */
const RIPPLE_REACH = 260
const RIPPLE_PUSH = 22
/** How fast the push travels outwards, in milliseconds per unit. */
const RIPPLE_PACE = 1.1

export interface Push {
  /** The drawing pushed, by its place in the table. */
  index: number
  /** Away from the poked drawing, in units of the backdrop. */
  dx: number
  dy: number
  /** When the push reaches it, in milliseconds. */
  delay: number
}

/**
 * The neighbours a poke on the drawing at `index` pushes aside: every one
 * within reach, away from it, the nearer the harder and the sooner.
 */
export function rippleFrom(table: readonly PlacedIngredient[], index: number): Push[] {
  const poked = table[index]
  if (!poked) return []
  const pushes: Push[] = []
  table.forEach((item, other) => {
    if (other === index) return
    const distance = Math.hypot(item.x - poked.x, item.y - poked.y)
    if (distance === 0 || distance >= RIPPLE_REACH) return
    const strength = RIPPLE_PUSH * (1 - distance / RIPPLE_REACH) ** 1.5
    pushes.push({
      index: other,
      dx: ((item.x - poked.x) / distance) * strength,
      dy: ((item.y - poked.y) / distance) * strength,
      delay: distance * RIPPLE_PACE,
    })
  })
  return pushes
}

/** Short marks all around a poked drawing, as path data around 0, 0 in its box's units. */
export function drawBurst(random: () => number = Math.random): string {
  const count = 10
  let path = ''
  for (let index = 0; index < count; index++) {
    const angle = ((index + random() * 0.4) / count) * Math.PI * 2
    const inner = 52 + random() * 4
    const outer = inner + 10 + random() * 6
    path +=
      `M${(Math.cos(angle) * inner).toFixed(1)} ${(Math.sin(angle) * inner).toFixed(1)}` +
      `L${(Math.cos(angle) * outer).toFixed(1)} ${(Math.sin(angle) * outer).toFixed(1)}`
  }
  return path
}
