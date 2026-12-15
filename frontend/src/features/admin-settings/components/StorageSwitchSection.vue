<script setup lang="ts">
/**
 * Where the uploaded files are kept. Moving them makes the chosen store the
 * one new uploads go to and moves every file there in the background; a
 * check reads every file and compares its checksum. The section polls the
 * progress while either runs and lists the files that failed. The
 * connection comes from the server's environment and is shown read-only,
 * the secret only as configured or not.
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useConfirm } from 'openvue/useconfirm'

import {
  checkStorage,
  getStores,
  switchStorage,
  type StorageProvider,
  type StorageSwitchStatus,
} from '@/features/admin-settings/api/system'
import { formatBytes } from '@/features/admin-settings/format'
import { moveProgress, moveRunning, shownStores, type Store } from '@/features/admin-settings/storageMove'
import { contentLocaleOf } from '@/shared/cookbook/contentLocale'
import { Permission } from '@/core/auth/permissions'
import { useAppToast } from '@/core/composables/useAppToast'
import { useCurrentUserStore } from '@/core/stores/currentUserStore'
import type { AppLocale } from '@/core/i18n'
import { formatDateTime } from '@/core/utils/dates'

const POLL_MS = 1000

const emit = defineEmits<{ changed: [] }>()

const { t, locale } = useI18n()
const toast = useAppToast()
const confirm = useConfirm()
const canSwitch = useCurrentUserStore().hasPermission(Permission.WRITE_SETTINGS)

const status = ref<StorageSwitchStatus | null>(null)
const switching = ref(false)
const checking = ref(false)
let timer: ReturnType<typeof setTimeout> | undefined

const tag = computed(() => contentLocaleOf(locale.value))
const move = computed(() => status.value?.move ?? null)
const stores = computed(() => shownStores(status.value?.stores ?? []))
const running = computed(() => moveRunning(move.value))
const progress = computed(() => (move.value ? moveProgress(move.value) : 0))
const isCheck = computed(() => move.value?.kind === 'check')
const connection = computed(() => status.value?.connection ?? null)
// The S3 fields matter once an endpoint is set or the store still holds files.
const showS3 = computed(() => {
  const current = status.value
  if (!current) return false
  return !!current.connection.endpoint_url || current.stores.some((store) => store.provider === 's3' && store.files > 0)
})
// Files outside the active store, such as failures of the last move, can be moved again.
const strayFiles = computed(() => {
  const current = status.value
  if (!current) return 0
  return current.stores.filter((store) => store.provider !== current.active).reduce((sum, store) => sum + store.files, 0)
})

async function load() {
  const wasRunning = running.value
  try {
    status.value = await getStores()
  } catch (err) {
    toast.error(err)
    return
  }
  // The readings above (files per kind, warnings) change once a run ends.
  if (wasRunning && !running.value) emit('changed')
  schedule()
}

function schedule() {
  clearTimeout(timer)
  if (running.value) timer = setTimeout(() => void load(), POLL_MS)
}

onMounted(() => void load())
onBeforeUnmount(() => clearTimeout(timer))

function providerName(provider: StorageProvider): string {
  return t(`adminArea.storage.providers.${provider}`)
}

function canMoveTo(store: Store): boolean {
  if (!canSwitch || !store.usable || switching.value) return false
  if (running.value) return isCheck.value || move.value?.target !== store.provider
  return store.provider !== status.value?.active || strayFiles.value > 0
}

function moveLabel(store: Store): string {
  return store.provider === status.value?.active && !running.value
    ? t('adminArea.storage.retry')
    : t('adminArea.storage.moveHere')
}

function requestSwitch(store: Store) {
  const count = status.value?.stores.filter((s) => s.provider !== store.provider).reduce((sum, s) => sum + s.files, 0) ?? 0
  confirm.require({
    header: t('adminArea.storage.confirmTitle', { name: providerName(store.provider) }),
    message: t('adminArea.storage.confirmMessage', { count, name: providerName(store.provider) }),
    acceptProps: { label: t('adminArea.storage.confirmAccept') },
    rejectProps: { label: t('common.cancel'), text: true },
    accept: () => void runSwitch(store.provider),
  })
}

async function runSwitch(provider: StorageProvider) {
  switching.value = true
  try {
    status.value = await switchStorage(provider)
    schedule()
    toast.success(t('adminArea.storage.started'))
  } catch (err) {
    toast.error(err)
  } finally {
    switching.value = false
  }
}

async function runCheck() {
  checking.value = true
  try {
    status.value = await checkStorage()
    schedule()
    toast.success(t('adminArea.storage.checkStarted'))
  } catch (err) {
    toast.error(err)
  } finally {
    checking.value = false
  }
}
</script>

<template>
  <section class="block">
    <div class="section-head">
      <h3 class="panel-title">{{ t('adminArea.storage.stores') }}</h3>
      <div v-if="canSwitch" class="section-actions">
        <Button
          :label="t('adminArea.storage.check')"
          icon="mdi mdi-shield-check-outline"
          outlined
          :disabled="!status || running"
          :loading="checking"
          @click="runCheck"
        />
      </div>
    </div>
    <template v-if="status">
      <p>
        {{ t('adminArea.storage.active') }} <strong>{{ providerName(status.active) }}</strong>
      </p>
      <ul class="rows">
        <li v-for="store in stores" :key="store.provider" class="row">
          <span class="store-name">
            {{ providerName(store.provider) }}
            <small class="text-muted">{{ t(`adminArea.storage.providerHints.${store.provider}`) }}</small>
          </span>
          <span class="store">
            <span>{{ t('adminArea.storage.usage', { count: store.files, size: formatBytes(store.bytes, tag) }) }}</span>
            <Tag v-if="store.provider === status.active" :value="t('adminArea.storage.activeTag')" severity="success" />
            <Tag
              v-if="!store.usable"
              v-tooltip.top="t(`adminArea.storage.unavailableHints.${store.provider}`)"
              :value="t('adminArea.storage.unavailable')"
              severity="warn"
            />
            <Button
              v-if="canMoveTo(store)"
              :label="moveLabel(store)"
              icon="mdi mdi-swap-horizontal"
              size="small"
              outlined
              :loading="switching"
              @click="requestSwitch(store)"
            />
          </span>
        </li>
      </ul>

      <template v-if="move">
        <h4>{{ isCheck ? t('adminArea.storage.sectionCheck') : t('adminArea.storage.sectionMove') }}</h4>
        <p v-if="move.target">
          {{ t('adminArea.storage.moveTarget', { name: providerName(move.target) }) }}
          <small class="text-muted">
            · {{ t('adminArea.storage.moveStarted', { when: formatDateTime(move.started_at, locale as AppLocale) }) }}
          </small>
        </p>
        <div v-if="running" class="progress">
          <ProgressBar :value="progress" />
          <small class="text-muted">
            {{
              t(isCheck ? 'adminArea.storage.checkRemaining' : 'adminArea.storage.moveRemaining', {
                moved: move.moved,
                remaining: move.remaining,
              })
            }}
          </small>
          <small v-if="move.current" class="text-muted current">
            {{ t('adminArea.storage.current', { label: move.current }) }}
          </small>
        </div>
        <p v-else>
          {{ t(`adminArea.storage.statuses.${move.status}`) }}
          <small v-if="move.finished_at" class="text-muted">
            · {{ formatDateTime(move.finished_at, locale as AppLocale) }}
          </small>
          <small class="text-muted">
            · {{ t(isCheck ? 'adminArea.storage.checked' : 'adminArea.storage.moved', { count: move.moved }) }}
          </small>
        </p>
        <Message v-if="isCheck && move.status === 'finished' && !move.failures.length" severity="success" :closable="false">
          {{ t('adminArea.storage.checkClean') }}
        </Message>
        <template v-if="move.failures.length">
          <Message severity="warn" :closable="false">
            {{ isCheck ? t('adminArea.storage.checkFailuresHint') : t('adminArea.storage.failuresHint') }}
          </Message>
          <ul class="rows">
            <li v-for="failure in move.failures" :key="failure.item_id" class="row">
              <span>{{ failure.label }}</span>
              <span class="text-muted">{{ t(`adminArea.storage.reasons.${failure.reason}`) }}</span>
            </li>
          </ul>
        </template>
      </template>

      <template v-if="connection">
        <h4>{{ t('adminArea.storage.sectionConnection') }}</h4>
        <p class="field-hint">{{ t('adminArea.storage.connectionHint') }}</p>
        <ul class="rows">
          <li class="row">
            <span>{{ t('adminArea.storage.localDir') }}</span>
            <code>{{ connection.local_dir }}</code>
          </li>
          <template v-if="showS3">
            <li class="row">
              <span>{{ t('adminArea.storage.endpoint') }}</span>
              <code>{{ connection.endpoint_url ?? t('adminArea.storage.notSet') }}</code>
            </li>
            <li class="row">
              <span>{{ t('adminArea.storage.bucket') }}</span>
              <code>{{ connection.bucket }}</code>
            </li>
            <li class="row">
              <span>{{ t('adminArea.storage.region') }}</span>
              <code>{{ connection.region }}</code>
            </li>
            <li class="row">
              <span>{{ t('adminArea.storage.accessKey') }}</span>
              <code>{{ connection.access_key ?? t('adminArea.storage.notSet') }}</code>
            </li>
            <li class="row">
              <span>{{ t('adminArea.storage.secret') }}</span>
              <Tag
                :value="connection.secret_configured ? t('adminArea.storage.secretConfigured') : t('adminArea.storage.secretMissing')"
                :severity="connection.secret_configured ? 'success' : 'secondary'"
              />
            </li>
          </template>
        </ul>
      </template>
    </template>
  </section>
</template>

<style scoped lang="scss">
.block {
  display: grid;
  gap: var(--space-2);

  p {
    margin: 0;
  }
}

.rows {
  display: grid;
  padding: 0;
  margin: 0;
  list-style: none;
}

.row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  padding: var(--space-1) 0;
  border-bottom: 1px solid var(--p-content-border-color);
}

.store-name {
  display: grid;
}

.store {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.progress {
  display: grid;
  gap: var(--space-1);
  max-width: 24rem;
}

.current {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
