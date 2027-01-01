/**
 * What a recipe card's menu offers. The card only names the chosen action;
 * the page that shows the card carries it out, because the dialogs behind
 * the actions are no business of a card that also sits in pickers.
 */
export type RecipeCardAction = 'cook' | 'shoppingList' | 'mealPlan' | 'favourite' | 'cooked'

/** How long a finger rests on a card before its menu opens, in milliseconds. */
export const LONG_PRESS_MS = 500

/** How far a finger may drift during a long press before it counts as scrolling, in pixels. */
export const LONG_PRESS_TOLERANCE = 10
