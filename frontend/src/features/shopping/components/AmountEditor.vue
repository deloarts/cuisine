<script setup lang="ts">
/**
 * Edits the amount of one shopping list item in place of its row. The input
 * opens focused with its whole value selected and asks a phone for the
 * decimal keypad, so the new amount can be typed straight away. Enter or the
 * check button saves, Escape or the discard button keeps the old amount. An
 * empty input clears the amount.
 */
import { nextTick, onMounted, ref, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'

const props = defineProps<{ amount: number | null; name: string; unit?: string; saving?: boolean }>()
const emit = defineEmits<{ save: [amount: number | null]; cancel: [] }>()
const { t } = useI18n()

const draft = ref<number | null>(props.amount)
const root = useTemplateRef<HTMLFormElement>('root')

// InputNumber asks for the numeric keypad without a decimal separator unless
// fraction digits are forced, so the inner input is told to ask for decimals.
// The keys are handled on the input itself, after InputNumber has read the
// typed text into the model.
const inputPt = { pcInputText: { root: { inputmode: 'decimal', onKeydown } } }

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter') {
    event.preventDefault()
    save()
  } else if (event.key === 'Escape') {
    event.preventDefault()
    emit('cancel')
  }
}

onMounted(async () => {
  await nextTick()
  const input = root.value?.querySelector('input')
  input?.focus()
  input?.select()
})

/** Saves a changed amount; an unchanged one just closes the editor. */
function save() {
  if (props.saving) return
  if (draft.value === props.amount) emit('cancel')
  else emit('save', draft.value)
}
</script>

<template>
  <form ref="root" class="amount-editor" @submit.prevent="save">
    <InputNumber
      v-model="draft"
      :aria-label="t('shopping.amountOf', { name })"
      :placeholder="t('shopping.amount')"
      :min="0"
      :max-fraction-digits="2"
      :disabled="saving"
      :pt="inputPt"
      highlight-on-focus
      class="amount-editor-input"
    />
    <span class="amount-editor-text">
      <strong v-if="unit" class="amount-editor-unit">{{ unit }}</strong>
      <slot />
    </span>
    <Button
      type="submit"
      icon="mdi mdi-check"
      text
      rounded
      :loading="saving"
      :aria-label="t('shopping.saveAmount', { name })"
    />
    <Button
      type="button"
      icon="mdi mdi-close"
      text
      rounded
      severity="secondary"
      :disabled="saving"
      :aria-label="t('shopping.discardAmount', { name })"
      @click="emit('cancel')"
    />
  </form>
</template>

<style scoped lang="scss">
.amount-editor {
  display: flex;
  flex: 1;
  align-items: center;
  gap: var(--space-2);
  min-width: 0;
  min-height: 3rem;
  padding-block: var(--space-1);
}

.amount-editor-input {
  flex: 0 0 5.5rem;

  :deep(input) {
    width: 100%;
  }
}

.amount-editor-text {
  flex: 1;
  min-width: 0;
  font-size: var(--font-size-lg);
  font-weight: 500;
  overflow-wrap: anywhere;
}

.amount-editor-unit {
  margin-inline-end: var(--space-1);
  font-weight: 700;
  white-space: nowrap;
}
</style>
