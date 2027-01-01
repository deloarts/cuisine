/**
 * The ingredients the sign-in backdrop is drawn from, as line drawings in a
 * box of 100 by 100 units with the middle at 50, 50. Each drawing is a single
 * path of open and closed strokes, drawn with one even line and no fill, so
 * every drawing has the same weight whatever its shape. The kitchen tools
 * beside them are in tools.ts.
 */
export interface Drawing {
  name: string
  path: string
}

/** A circle as path data, for the round parts of a drawing. */
export function circle(x: number, y: number, r: number): string {
  return `M${x + r} ${y}a${r} ${r} 0 1 0 ${-2 * r} 0a${r} ${r} 0 1 0 ${2 * r} 0`
}

/** A grain of the wheat ear: a pointed oval from the stalk, to one side. */
function grain(y: number, side: 1 | -1): string {
  const tip = 50 + side * 13
  return `M50 ${y + 7}Q${tip} ${y + 6} ${tip} ${y - 5}Q${50 + side * 2} ${y - 3} 50 ${y + 7}`
}

/** Lines from the middle outwards, like the segments of a citrus slice. */
function spokes(count: number, inner: number, outer: number): string {
  let path = ''
  for (let index = 0; index < count; index++) {
    const angle = (index / count) * Math.PI * 2
    const x1 = 50 + Math.cos(angle) * inner
    const y1 = 50 + Math.sin(angle) * inner
    const x2 = 50 + Math.cos(angle) * outer
    const y2 = 50 + Math.sin(angle) * outer
    path += `M${x1.toFixed(1)} ${y1.toFixed(1)}L${x2.toFixed(1)} ${y2.toFixed(1)}`
  }
  return path
}

/** Pods around the middle, each with a seed, like star anise. */
function pods(count: number): string {
  let path = ''
  const at = (angle: number, radius: number) =>
    `${(50 + Math.cos(angle) * radius).toFixed(1)} ${(50 + Math.sin(angle) * radius).toFixed(1)}`
  for (let index = 0; index < count; index++) {
    const angle = (index / count) * Math.PI * 2 - Math.PI / 2
    path += `M50 50Q${at(angle - 0.45, 34)} ${at(angle, 42)}Q${at(angle + 0.45, 34)} 50 50`
    const [x, y] = at(angle, 25).split(' ').map(Number) as [number, number]
    path += circle(x, y, 3)
  }
  return path
}

/** A rolled stick of cinnamon from one end to the other, with the curl showing at the first end. */
function cinnamonStick(x1: number, y1: number, x2: number, y2: number): string {
  const length = Math.hypot(x2 - x1, y2 - y1)
  const px = (-(y2 - y1) / length) * 5
  const py = ((x2 - x1) / length) * 5
  const line = (side: number) =>
    `M${(x1 + px * side).toFixed(1)} ${(y1 + py * side).toFixed(1)}L${(x2 + px * side).toFixed(1)} ${(y2 + py * side).toFixed(1)}`
  return line(1) + line(-1) + circle(x1, y1, 5) + `M${x1} ${y1}m-2 0a2 2 0 1 0 2 -2`
}

/** A sprig of needles in pairs along a stalk, like rosemary. */
function sprig(): string {
  const [x1, y1, x2, y2] = [30, 92, 70, 12]
  let path = `M${x1} ${y1}L${x2} ${y2}`
  const length = Math.hypot(x2 - x1, y2 - y1)
  const [dx, dy] = [(x2 - x1) / length, (y2 - y1) / length]
  for (let step = 1; step <= 7; step++) {
    const t = step / 8
    const [x, y] = [x1 + (x2 - x1) * t, y1 + (y2 - y1) * t]
    for (const side of [1, -1]) {
      const angle = Math.atan2(dy, dx) + side * 0.9
      path += `M${x.toFixed(1)} ${y.toFixed(1)}l${(Math.cos(angle) * 12).toFixed(1)} ${(Math.sin(angle) * 12).toFixed(1)}`
    }
  }
  return path
}

export const INGREDIENTS: readonly Drawing[] = [
  {
    name: 'carrot',
    path:
      'M33 31Q50 22 67 31L53 91Q50 96 47 91Z' +
      'M39 46L50 47M61 60L50 61M44 75L51 76' +
      'M50 29Q43 16 35 10M50 29Q50 15 52 5M50 29Q58 17 67 12',
  },
  {
    name: 'tomato',
    path:
      'M50 32C74 32 88 46 88 63C88 80 72 91 50 91C28 91 12 80 12 63C12 46 26 32 50 32Z' +
      'M50 36L39 29M50 36L61 29M50 36L43 43M50 36L58 43' +
      'M50 36L50 23Q51 18 57 17' +
      'M26 58Q27 50 34 46',
  },
  {
    name: 'garlic',
    path:
      'M50 12C53 23 58 30 70 38C86 49 86 72 72 84C64 91 36 91 28 84C14 72 14 49 30 38C42 30 47 23 50 12Z' +
      'M50 40Q44 62 50 88M38 45Q30 63 38 86M62 45Q70 63 62 86' +
      'M40 89L38 96M50 90L50 97M60 89L62 96',
  },
  {
    name: 'fish',
    path:
      'M10 50C26 30 56 28 72 50C56 72 26 70 10 50Z' +
      'M72 50L91 34Q85 50 91 66Z' +
      circle(24, 46, 3) +
      'M35 38Q41 50 35 62' +
      'M47 44Q51 50 47 56M57 44Q61 50 57 56',
  },
  {
    name: 'lemon',
    path:
      'M13 54Q15 46 21 44C29 28 69 28 77 44Q83 46 85 54Q83 62 77 64C69 80 29 80 21 64Q15 62 13 54Z' +
      'M55 32Q64 16 80 17Q74 31 55 32Z' +
      'M31 46Q39 40 49 40',
  },
  {
    name: 'chili',
    path:
      'M31 24C22 42 30 65 52 80C64 88 78 92 89 90C77 84 63 74 55 61C47 47 45 33 45 24Z' +
      'M31 24Q38 17 45 24M38 21Q37 11 43 6',
  },
  {
    name: 'mushroom',
    path:
      'M13 53C13 27 87 27 87 53Q87 57 81 57L19 57Q13 57 13 53Z' +
      'M38 57Q36 76 34 88Q50 94 66 88Q64 76 62 57' +
      circle(33, 43, 4) +
      circle(55, 38, 3) +
      circle(70, 47, 3),
  },
  {
    name: 'onion',
    path:
      'M50 18C54 31 82 40 82 62C82 80 68 90 50 90C32 90 18 80 18 62C18 40 46 31 50 18Z' +
      'M50 18L50 7M50 13Q56 7 61 5' +
      'M50 31C40 43 34 57 38 87M50 31C60 43 66 57 62 87' +
      'M44 90L42 96M50 90L50 97M56 90L58 96',
  },
  {
    name: 'egg',
    path:
      'M21 41C18 25 40 16 52 22C62 12 85 20 82 38C96 48 89 74 72 77C66 91 40 92 32 81C14 81 8 56 21 41Z' +
      circle(52, 51, 14) +
      'M44 47Q46 41 52 39',
  },
  {
    name: 'peas',
    path:
      'M8 64C28 42 70 35 92 40C80 61 50 75 8 64Z' +
      circle(32, 56, 6) +
      circle(48, 52, 6) +
      circle(64, 49, 6) +
      'M92 40Q97 32 92 25',
  },
  {
    name: 'cheese',
    path:
      'M12 62L70 30L88 44L88 70L12 86Z' +
      'M12 62L88 44' +
      circle(34, 72, 5) +
      circle(58, 67, 4) +
      circle(76, 58, 3),
  },
  {
    name: 'basil',
    path:
      'M50 93Q50 60 52 18' +
      'M51 71C36 71 24 61 22 48C36 48 48 56 51 71Z' +
      'M51 56C64 54 76 44 78 32C64 32 54 42 51 56Z' +
      'M52 36C44 30 42 20 46 10C54 16 56 26 52 36Z',
  },
  {
    name: 'pear',
    path:
      'M50 21C58 21 60 30 60 38C60 46 76 54 76 72C76 86 64 94 50 94C36 94 24 86 24 72C24 54 40 46 40 38C40 30 42 21 50 21Z' +
      'M50 21Q50 13 54 8' +
      'M53 15Q62 6 71 10Q63 19 53 15Z',
  },
  {
    name: 'wheat',
    path:
      'M50 96L50 24' +
      [30, 44, 58, 72].map((y) => grain(y, -1) + grain(y, 1)).join('') +
      'M50 24Q44 14 50 5Q56 14 50 24Z',
  },
  {
    name: 'bread',
    path:
      'M12 62C12 42 30 35 50 35C70 35 88 42 88 62L88 78Q88 84 82 84L18 84Q12 84 12 78Z' +
      'M29 46Q36 52 34 61M48 44Q55 50 53 59M67 46Q74 52 72 61',
  },
  {
    name: 'strawberry',
    path:
      'M50 31C70 29 86 39 82 57C78 75 60 90 50 94C40 90 22 75 18 57C14 39 30 29 50 31Z' +
      'M50 31L37 21M50 31L63 21M50 31L50 16' +
      'M36 49L38 53M52 47L54 51M66 51L64 55M43 65L45 69M59 67L57 71M50 80L50 84',
  },
  {
    name: 'cherries',
    path:
      circle(32, 74, 13) +
      circle(66, 77, 13) +
      'M32 61Q40 32 58 15M66 64Q62 38 58 15' +
      'M58 15Q72 6 85 14Q72 23 58 15Z',
  },
  {
    name: 'broccoli',
    path:
      'M28 52C16 52 14 34 26 30C26 16 44 12 50 22C58 10 78 16 76 30C88 32 88 52 74 52Z' +
      'M40 52L38 88Q50 92 62 88L60 52' +
      'M50 70L43 58M50 70L57 58M50 70L50 86',
  },
  {
    name: 'avocado',
    path:
      'M50 10C62 10 66 26 70 38C80 52 84 64 80 76C76 88 64 94 50 94C36 94 24 88 20 76C16 64 20 52 30 38C34 26 38 10 50 10Z' +
      'M50 22C58 22 60 34 64 42C72 54 76 64 72 74C68 84 60 88 50 88C40 88 32 84 28 74C24 64 28 54 36 42C40 34 42 22 50 22Z' +
      circle(50, 66, 12),
  },
  {
    name: 'banana',
    path:
      'M16 30C20 64 48 86 84 76Q90 74 88 68C60 72 34 58 26 28Q22 22 16 30Z' +
      'M16 30L11 23M88 68L94 63' +
      'M27 44C36 60 52 70 72 72',
  },
  {
    name: 'potato',
    path:
      'M20 46C20 28 44 20 62 24C82 28 90 44 86 60C82 78 64 86 44 84C26 82 20 64 20 46Z' +
      'M37 41L41 43M61 37L59 41M66 62L70 63M42 66L44 70',
  },
  {
    name: 'corn',
    path:
      'M50 12C64 12 68 36 66 58C64 73 58 82 50 84C42 82 36 73 34 58C32 36 36 12 50 12Z' +
      'M50 14L50 82M37 30L63 30M35 44L65 44M35 58L65 58M40 71L60 71' +
      'M44 86C30 80 20 64 22 44C28 62 36 72 46 76M56 86C70 80 80 64 78 44C72 62 64 72 54 76',
  },
  {
    name: 'eggplant',
    path:
      'M60 26C74 30 80 44 76 60C72 80 56 92 40 90C24 88 16 74 22 60C28 48 40 44 44 34C48 26 52 24 60 26Z' +
      'M44 34Q50 20 64 24Q70 32 60 38' +
      'M60 26L66 11',
  },
  {
    name: 'shrimp',
    path:
      'M70 22C88 30 92 56 78 72C66 86 44 88 32 80L40 70C50 76 64 72 70 60C76 48 72 36 62 32Z' +
      'M73 40L83 36M74 52L87 54M68 64L78 72' +
      'M32 80L18 88M32 80L22 71' +
      'M62 32Q44 18 24 20M65 30Q52 12 35 8' +
      circle(69, 29, 2),
  },
  {
    name: 'grapes',
    path:
      circle(40, 40, 9) +
      circle(59, 40, 9) +
      circle(31, 56, 9) +
      circle(50, 56, 9) +
      circle(69, 56, 9) +
      circle(40, 72, 9) +
      circle(59, 72, 9) +
      circle(50, 87, 8) +
      'M50 31L51 15M51 21Q63 10 75 16Q65 27 51 21Z',
  },
  {
    name: 'pepper',
    path:
      'M50 26C60 20 78 24 82 40C86 56 80 80 66 88C60 92 54 88 50 86C46 88 40 92 34 88C20 80 14 56 18 40C22 24 40 20 50 26Z' +
      'M50 30Q46 57 50 86' +
      'M50 26Q50 14 58 10',
  },
  {
    name: 'drumstick',
    path:
      'M60 14C80 12 94 32 84 50C76 64 60 64 52 58C44 50 42 32 50 22C52 18 56 15 60 14Z' +
      'M52 58L31 79' +
      circle(25, 79, 6) +
      circle(31, 86, 6) +
      'M66 26Q76 28 78 38',
  },
  {
    name: 'olives',
    path:
      'M12 84Q50 62 90 18' +
      'M30 73Q24 60 35 55Q40 67 30 73Z' +
      'M52 60Q59 48 70 51Q62 63 52 60Z' +
      'M69 40Q64 27 74 24Q79 37 69 40Z' +
      circle(44, 78, 6) +
      circle(80, 46, 6),
  },
  {
    name: 'radish',
    path:
      'M50 42C68 42 76 56 70 70C66 80 56 85 50 93C44 85 34 80 30 70C24 56 32 42 50 42Z' +
      'M50 42Q40 24 27 21Q33 36 50 42M50 42Q60 22 74 19Q68 36 50 42M50 42L50 15' +
      'M50 93L50 99',
  },
  {
    name: 'orange',
    path: circle(50, 50, 38) + circle(50, 50, 31) + spokes(7, 6, 28),
  },
  {
    name: 'apple',
    path:
      'M50 32C58 24 80 26 84 48C88 70 72 90 60 90C56 90 54 88 50 88C46 88 44 90 40 90C28 90 12 70 16 48C20 26 42 24 50 32Z' +
      'M50 32Q50 20 56 14' +
      'M53 24Q63 14 75 18Q65 28 53 24Z' +
      'M28 50Q29 42 35 38',
  },
  {
    name: 'anise',
    path: pods(8),
  },
  {
    name: 'pineapple',
    path:
      'M50 38C68 38 74 54 74 68C74 84 64 94 50 94C36 94 26 84 26 68C26 54 32 38 50 38Z' +
      'M32 50L66 88M28 64L54 93M44 40L72 72M68 50L34 88M72 64L46 93M56 40L28 72' +
      'M40 39L32 22L46 34L50 8L54 34L68 22L60 39',
  },
  {
    name: 'watermelon',
    path:
      'M10 40L90 40C90 66 72 88 50 88C28 88 10 66 10 40Z' +
      'M18 40C18 62 32 80 50 80C68 80 82 62 82 40' +
      'M34 52L36 57M50 50L50 56M66 52L64 57M42 64L44 69M58 64L56 69',
  },
  {
    name: 'pumpkin',
    path:
      'M50 34C30 30 12 44 12 62C12 80 30 90 50 88C70 90 88 80 88 62C88 44 70 30 50 34Z' +
      'M50 34C40 46 40 76 50 88M50 34C60 46 60 76 50 88M34 33C22 48 24 76 36 88M66 33C78 48 76 76 64 88' +
      'M50 34Q48 22 54 14M54 18Q64 10 71 18',
  },
  {
    name: 'cucumber',
    path:
      'M22 80C12 70 20 56 30 48L62 20C72 12 86 14 88 26C90 36 82 44 74 50L40 80C34 86 28 86 22 80Z' +
      'M38 58L41 57M52 45L55 44M66 33L69 32M50 63L53 62M64 50L67 49' +
      'M85 18L90 12',
  },
  {
    name: 'asparagus',
    path:
      'M38 92L40 26M50 94L50 20M62 92L60 26' +
      'M40 26Q36 18 40 10Q44 18 40 26M50 20Q46 12 50 4Q54 12 50 20M60 26Q56 18 60 10Q64 18 60 26' +
      'M40 44L36 40M50 40L54 36M60 46L64 42M40 60L44 56M50 58L46 54' +
      'M34 76Q50 82 66 76',
  },
  {
    name: 'croissant',
    path:
      'M10 66C14 46 30 34 50 34C70 34 86 46 90 66Q86 74 78 70C72 60 62 55 50 55C38 55 28 60 22 70Q14 74 10 66Z' +
      'M30 40Q37 49 34 58M50 34Q53 44 50 55M70 40Q63 49 66 58',
  },
  {
    name: 'pretzel',
    path:
      'M50 86C20 86 10 60 20 44C30 28 50 34 50 50C50 34 70 28 80 44C90 60 80 86 50 86Z' +
      'M50 50L34 74M50 50L66 74' +
      'M30 56L31 58M70 56L69 58M50 78L50 80',
  },
  {
    name: 'farfalle',
    path:
      'M50 50C40 40 24 30 16 36C10 44 10 56 16 64C24 70 40 60 50 50C60 40 76 30 84 36C90 44 90 56 84 64C76 70 60 60 50 50Z' +
      'M46 44Q50 50 46 56M54 44Q50 50 54 56' +
      'M19 43L23 45M17 50L21 50M19 57L23 55M81 43L77 45M83 50L79 50M81 57L77 55',
  },
  {
    name: 'steak',
    path:
      'M22 34C34 20 66 18 80 30C92 42 88 62 76 74C62 88 36 88 24 76C12 64 12 46 22 34Z' +
      'M40 30L54 50L40 72M54 50L78 46' +
      'M27 40C23 50 25 63 31 71',
  },
  {
    name: 'sausage',
    path:
      'M14 38Q14 28 26 28L38 28Q48 28 48 38Q48 48 38 48L26 48Q14 48 14 38Z' +
      'M52 64Q52 54 64 54L76 54Q86 54 86 64Q86 74 76 74L64 74Q52 74 52 64Z' +
      'M46 45Q50 50 54 56M48 51L52 49' +
      'M14 38L8 34M14 38L8 42M86 64L92 60M86 64L92 68' +
      'M24 33Q31 31 38 32M62 59Q69 57 76 58'
  },
  {
    name: 'octopus',
    path:
      'M30 52C26 26 40 12 50 12C60 12 74 26 70 52Z' +
      'M32 52Q24 66 13 63M41 53Q37 71 26 80M50 53Q50 73 44 89M59 53Q63 71 74 80M68 52Q76 66 87 63' +
      circle(42, 36, 3) +
      circle(58, 36, 3),
  },
  {
    name: 'cinnamon',
    path: cinnamonStick(22, 60, 74, 16) + cinnamonStick(28, 84, 80, 40) + 'M45 46Q54 54 56 66',
  },
  {
    name: 'ginger',
    path:
      'M12 66C12 58 20 54 28 56L40 56C40 44 46 36 54 38C60 40 60 48 56 56L66 56C66 46 74 42 80 46C86 50 84 58 78 62C86 64 90 72 84 78C80 82 72 80 66 76L28 76C18 78 12 74 12 66Z' +
      'M30 58L30 74M48 58L48 76M70 60L70 76' +
      'M54 38L56 30'
  },
  {
    name: 'milk',
    path:
      'M40 10L60 10L60 18Q60 26 68 34Q74 40 74 50L74 86Q74 92 68 92L32 92Q26 92 26 86L26 50Q26 40 32 34Q40 26 40 18Z' +
      'M40 18L60 18M26 56L74 56M26 78L74 78' +
      'M50 60Q44 68 50 73Q56 68 50 60Z',
  },
  {
    name: 'honey',
    path:
      'M24 40Q24 34 30 34L70 34Q76 34 76 40L76 84Q76 92 68 92L32 92Q24 92 24 84Z' +
      'M28 24L72 24L72 34L28 34Z' +
      'M24 46Q30 46 32 52Q34 60 38 52Q42 44 48 46Q56 48 60 58Q62 64 64 56Q68 46 76 46',
  },
  {
    name: 'peach',
    path:
      'M50 26C70 20 90 36 88 58C86 80 68 92 50 92C32 92 14 80 12 58C10 36 30 20 50 26Z' +
      'M50 28C42 42 42 60 48 74' +
      'M52 24Q60 8 78 10Q70 26 52 24Z' +
      'M50 26L48 18',
  },
  {
    name: 'walnut',
    path:
      'M50 14C72 14 84 32 84 52C84 74 70 90 50 90C30 90 16 74 16 52C16 32 28 14 50 14Z' +
      'M50 14L50 90' +
      'M30 34Q40 40 34 50Q28 58 38 66M70 34Q60 40 66 50Q72 58 62 66' +
      'M26 56L32 58M74 56L68 58',
  },
  {
    name: 'rosemary',
    path: sprig(),
  },
  {
    name: 'cabbage',
    path:
      'M50 14C74 14 90 32 90 54C90 76 72 92 50 92C28 92 10 76 10 54C10 32 26 14 50 14Z' +
      'M50 92L50 30M50 70L32 50M50 58L66 40M50 80L70 66M50 46L38 34' +
      'M10 54C20 50 30 56 34 66M90 54C80 50 70 56 66 66',
  },
  {
    name: 'pomegranate',
    path:
      'M50 30C72 30 88 46 88 64C88 82 72 93 50 93C28 93 12 82 12 64C12 46 28 30 50 30Z' +
      'M38 32L33 13L43 22L50 7L57 22L67 13L62 32' +
      'M26 60Q28 50 36 44'
  },
]
