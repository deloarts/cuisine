import { circle, type Drawing } from '@/app/layouts/pantry/ingredients'

/**
 * The kitchen tools scattered among the ingredients on the sign-in backdrop,
 * drawn the same way: a single path in a box of 100 by 100 units, one even
 * line and no fill.
 */
export const TOOLS: readonly Drawing[] = [
  {
    name: 'whisk',
    path:
      'M50 62C30 50 30 14 50 8C70 14 70 50 50 62ZM50 62C41 48 41 18 50 8C59 18 59 48 50 62Z' +
      'M45 66L55 66L55 92Q55 96 50 96Q45 96 45 92Z',
  },
  {
    name: 'spoon',
    path: 'M50 8C62 8 66 20 66 30C66 42 58 48 53 50L54 92Q54 96 50 96Q46 96 46 92L47 50C42 48 34 42 34 30C34 20 38 8 50 8Z',
  },
  {
    name: 'fork',
    path:
      'M38 8L38 30M46 8L46 30M54 8L54 30M62 8L62 30' +
      'M38 30Q38 42 50 44Q62 42 62 30' +
      'M47 44L46 92Q46 96 50 96Q54 96 54 92L53 44',
  },
  {
    name: 'knife',
    path:
      'M42 60L42 10Q42 6 46 8C60 18 62 42 58 60Z' +
      'M41 60L59 60L57 93Q57 96 50 96Q43 96 43 93Z' +
      circle(50, 71, 2) +
      circle(50, 85, 2),
  },
  {
    name: 'rolling pin',
    path:
      'M24 64L64 24C70 18 80 28 74 34L34 74C28 80 18 70 24 64Z' +
      'M28 70L14 84M70 30L84 16' +
      circle(11, 87, 4) +
      circle(87, 13, 4),
  },
  {
    name: 'pan',
    path: circle(40, 58, 28) + circle(40, 58, 21) + 'M60 38L86 12Q90 8 93 11Q95 14 91 17L65 43',
  },
  {
    name: 'pot',
    path:
      'M18 44L82 44L78 84Q78 90 72 90L28 90Q22 90 22 84Z' +
      'M12 44Q50 26 88 44' +
      'M44 33Q50 22 56 33' +
      'M18 52Q6 52 6 59Q6 65 19 65M82 52Q94 52 94 59Q94 65 81 65',
  },
  {
    name: 'ladle',
    path: 'M24 60C24 80 44 92 58 82C66 76 68 66 64 60Z' + 'M64 60L80 14Q82 8 76 8Q71 8 71 13L58 58',
  },
  {
    name: 'spatula',
    path:
      'M34 10L66 10L62 50L38 50Z' +
      'M44 18L44 42M50 18L50 42M56 18L56 42' +
      'M47 50L46 92Q46 96 50 96Q54 96 54 92L53 50',
  },
  {
    name: 'grater',
    path:
      'M30 16L70 16L80 92L20 92Z' +
      'M40 16Q40 5 50 5Q60 5 60 16' +
      'M38 34L44 34M56 34L62 34M36 50L42 50M58 50L64 50M34 66L40 66M60 66L66 66M32 80L38 80M62 80L68 80',
  },
  {
    name: 'mortar',
    path:
      'M14 50L86 50C86 74 70 90 50 90C30 90 14 74 14 50Z' +
      'M10 50L90 50' +
      'M36 90L32 96L68 96L64 90' +
      'M56 50L78 12Q82 6 88 10Q92 14 86 20L64 50',
  },
  {
    name: 'pepper mill',
    path:
      'M40 8L60 8L60 16Q60 20 56 22L56 30Q68 36 68 52Q68 64 60 70L62 88Q62 94 56 94L44 94Q38 94 38 88L40 70Q32 64 32 52Q32 36 44 30L44 22Q40 20 40 16Z' +
      'M50 8L50 2M44 22L56 22',
  },
  {
    name: 'measuring cup',
    path:
      'M24 30L72 30L68 88Q68 92 64 92L32 92Q28 92 28 88Z' +
      'M24 30L18 25' +
      'M72 40Q88 40 88 56Q88 70 70 72' +
      'M30 46L40 46M30 60L44 60M30 74L40 74',
  },
  {
    name: 'cutting board',
    path:
      'M10 30Q10 24 16 24L72 24Q78 24 78 30L78 80Q78 86 72 86L16 86Q10 86 10 80Z' +
      'M78 46L88 46Q93 46 93 51L93 59Q93 64 88 64L78 64' +
      circle(86, 55, 3) +
      'M26 52L48 40M30 68L54 54',
  },
  {
    name: 'oven mitt',
    path:
      'M30 92L30 50C30 34 36 18 52 18C66 18 72 30 72 44L72 56C76 48 88 48 88 58C88 66 80 76 74 82L74 92Z' +
      'M28 80L76 80',
  },
  {
    name: 'cleaver',
    path: 'M12 22L68 22L68 66L12 66Z' + circle(23, 32, 4) + 'M68 38L92 38Q95 38 95 41L95 47Q95 50 92 50L68 50',
  },
  {
    name: 'chef hat',
    path:
      'M28 60C14 60 10 40 22 34C22 18 40 12 50 22C60 12 78 18 78 34C90 40 86 60 72 60L72 88L28 88Z' +
      'M28 74L72 74' +
      'M40 60L40 74M60 60L60 74',
  },
]
