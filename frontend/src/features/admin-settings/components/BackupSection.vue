<script setup lang="ts">
/**
 * The backup part of the Storage and backup tab, through Ark, the backup
 * sidecar: its state and problems, runs started by hand with their
 * progress, the schedule and retention, the cloud tier and encryption
 * (read-only, they come from Ark's env), the kept backups and how to
 * restore one. There is no restore or download button on purpose: a restore
 * runs Ark's one-shot restore service from stack variables, which this
 * section fills in for copying.
 */
import { computed, onBeforeUnmount, onMounted, reactive, ref, useId } from 'vue'
import { useI18n } from 'vue-i18n'

import {
  acceptSourceShrink,
  getBackupRun,
  getBackups,
  saveBackupConfig,
  startBackupRun,
  testBackupCloud,
  type Backup,
  type BackupConfig,
  type BackupRun,
  type BackupRunTrigger,
  type Backups,
} from '@/features/admin-settings/api/backups'
import {
  restoreVariables,
  runActive,
  runProgress,
  shrunkSources,
  type StackVariable,
  weekdayName,
} from '@/features/admin-settings/backups'
import { formatBytes } from '@/features/admin-settings/format'
import { contentLocaleOf } from '@/shared/cookbook/contentLocale'
import { Permission } from '@/core/auth/permissions'
import { useAppToast } from '@/core/composables/useAppToast'
import { useCurrentUserStore } from '@/core/stores/currentUserStore'
import type { AppLocale } from '@/core/i18n'
import { formatDateTime } from '@/core/utils/dates'

const POLL_MS = 2000

const { t, te, locale } = useI18n()
const toast = useAppToast()
const canWrite = useCurrentUserStore().hasPermission(Permission.WRITE_SETTINGS)
const uid = useId()

const overview = ref<Backups | null>(null)
const failed = ref(false)
const run = ref<BackupRun | null>(null)
const starting = ref<BackupRunTrigger | null>(null)
const saving = ref(false)
const testingCloud = ref(false)
const confirming = ref<string | null>(null)
const form = reactive<BackupConfig>({ hour_utc: 3, keep_days: 14, keep_min: 7, pre_migration_revisions: 5, restore_weekday: 7 })
const restoreOf = ref<Backup | null>(null)
const variables = ref<StackVariable[]>([])
let timer: ReturnType<typeof setTimeout> | undefined

const tag = computed(() => contentLocaleOf(locale.value))
const status = computed(() => overview.value?.status ?? null)
const problems = computed(() => status.value?.problems ?? [])
const shrunk = computed(() => shrunkSources(status.value?.last_run))
const progress = computed(() => (run.value ? runProgress(run.value) : null))
const dirty = computed(() => {
  const stored = overview.value?.config
  return !!stored && (Object.keys(form) as (keyof BackupConfig)[]).some((key) => form[key] !== stored[key])
})
const weekdays = computed(() => [1, 2, 3, 4, 5, 6, 7].map((day) => ({ value: day, label: weekdayName(day, tag.value) })))

/** A label from a group of keys, or Ark's own word when the key is unknown. */
function label(group: string, value: string | null | undefined): string {
  if (!value) return ''
  const key = `adminArea.backup.${group}.${value}`
  return te(key) ? t(key) : value
}

function when(iso: string | null | undefined): string {
  return iso ? formatDateTime(iso, locale.value as AppLocale) : t('adminArea.backup.never')
}

async function load() {
  try {
    overview.value = await getBackups()
    failed.value = false
  } catch {
    failed.value = true
    return
  }
  if (overview.value.config) Object.assign(form, overview.value.config)
  const running = overview.value.status?.running
  if (running && !runActive(run.value)) {
    run.value = running
    schedule()
  }
}

function schedule() {
  clearTimeout(timer)
  if (runActive(run.value)) timer = setTimeout(() => void poll(), POLL_MS)
}

async function poll() {
  const current = run.value
  if (!current) return
  try {
    run.value = await getBackupRun(current.id)
  } catch {
    // Ark may be busy for a moment; the next poll asks again.
  }
  if (runActive(run.value)) schedule()
  else await load()
}

onMounted(() => void load())
onBeforeUnmount(() => clearTimeout(timer))

async function start(trigger: BackupRunTrigger) {
  starting.value = trigger
  try {
    run.value = await startBackupRun(trigger)
    schedule()
    toast.success(t('adminArea.backup.runStarted'))
  } catch (err) {
    toast.error(err, 'adminArea.backup.runFailed')
  } finally {
    starting.value = null
  }
}

async function saveConfig() {
  saving.value = true
  try {
    const saved = await saveBackupConfig({ ...form })
    if (overview.value) overview.value = { ...overview.value, config: saved }
    Object.assign(form, saved)
    toast.success(t('adminArea.backup.saved'))
  } catch (err) {
    toast.error(err, 'adminArea.backup.saveFailed')
  } finally {
    saving.value = false
  }
}

async function testCloud() {
  testingCloud.value = true
  try {
    const result = await testBackupCloud()
    if (result.ok) toast.success(t('adminArea.backup.cloudOk'))
    else toast.error(new Error(result.message ?? t('adminArea.backup.cloudFailed')), 'adminArea.backup.cloudFailed')
  } catch (err) {
    toast.error(err, 'adminArea.backup.cloudFailed')
  } finally {
    testingCloud.value = false
  }
}

async function acceptShrink(source: string) {
  confirming.value = source
  try {
    await acceptSourceShrink(source)
    toast.success(t('adminArea.backup.shrinkAccepted'))
    await load()
  } catch (err) {
    toast.error(err, 'adminArea.backup.shrinkFailed')
  } finally {
    confirming.value = null
  }
}

function openRestore(backup: Backup) {
  restoreOf.value = backup
  variables.value = restoreVariables(backup.id, new Date())
}

async function copy(text: string) {
  await navigator.clipboard.writeText(text)
  toast.success(t('adminArea.backup.copied'))
}

const restoreVisible = computed({
  get: () => restoreOf.value !== null,
  set: (visible: boolean) => {
    if (!visible) restoreOf.value = null
  },
})
</script>

<template>
  <section class="block">
    <div class="section-head">
      <h3 class="panel-title">{{ t('adminArea.backup.title') }}</h3>
      <div v-if="canWrite && status" class="section-actions">
        <Button
          :label="t('adminArea.backup.backupNow')"
          icon="mdi mdi-backup-restore"
          outlined
          :disabled="runActive(run) || status.paused.paused"
          :loading="starting === 'manual'"
          @click="start('manual')"
        />
        <Button
          :label="t('adminArea.backup.restoreTestNow')"
          icon="mdi mdi-flask-outline"
          outlined
          :disabled="runActive(run)"
          :loading="starting === 'restore-test'"
          @click="start('restore-test')"
        />
        <Button
          :label="t('adminArea.backup.verifyNow')"
          icon="mdi mdi-shield-check-outline"
          outlined
          :disabled="runActive(run)"
          :loading="starting === 'verify'"
          @click="start('verify')"
        />
      </div>
    </div>

    <Message v-if="failed" severity="error" :closable="false">{{ t('adminArea.backup.loadFailed') }}</Message>
    <p v-else-if="overview && !overview.enabled" class="field-hint">{{ t('adminArea.backup.disabled') }}</p>

    <template v-else-if="overview && status">
      <Message
        v-for="problem in problems"
        :key="problem.code"
        :severity="problem.severity === 'error' ? 'error' : 'warn'"
        :closable="false"
      >
        {{ problem.message }}
      </Message>

      <ul class="rows">
        <li class="row">
          <span>{{ t('adminArea.backup.state') }}</span>
          <span>
            <Tag
              :value="status.healthy ? t('adminArea.backup.healthy') : t('adminArea.backup.unhealthy')"
              :severity="status.healthy ? 'success' : 'danger'"
            />
            <small v-if="status.ark_version" class="text-muted"> · Ark {{ status.ark_version }}</small>
          </span>
        </li>
        <li v-for="source in shrunk" :key="source" class="row">
          <span>
            {{ t('adminArea.backup.shrunk', { source }) }}
            <small class="text-muted block-hint">{{ t('adminArea.backup.shrunkHint') }}</small>
          </span>
          <Button
            v-if="canWrite"
            :label="t('adminArea.backup.acceptShrink')"
            icon="mdi mdi-check"
            size="small"
            outlined
            :loading="confirming === source"
            @click="acceptShrink(source)"
          />
        </li>
        <li class="row">
          <span>{{ t('adminArea.backup.lastRun') }}</span>
          <span v-if="status.last_run">
            {{ label('runStates', status.last_run.state) }}
            <small class="text-muted">
              · {{ label('triggers', status.last_run.trigger) }} · {{ when(status.last_run.finished ?? status.last_run.started) }}
            </small>
            <small v-if="status.last_run.error_message" class="error block-hint">{{ status.last_run.error_message }}</small>
          </span>
          <span v-else>{{ t('adminArea.backup.never') }}</span>
        </li>
        <li class="row">
          <span>{{ t('adminArea.backup.lastSuccess') }}</span>
          <span>{{ when(status.last_success) }}</span>
        </li>
        <li class="row">
          <span>{{ t('adminArea.backup.nextRun') }}</span>
          <span>
            {{ status.paused.paused ? t('adminArea.backup.paused', { until: when(status.paused.until) }) : when(status.next_run) }}
          </span>
        </li>
        <li class="row">
          <span>{{ t('adminArea.backup.lastRestoreTest') }}</span>
          <span v-if="status.last_restore_test_finished">
            <Tag
              :value="status.last_restore_test_ok ? t('adminArea.backup.passed') : t('adminArea.backup.failed')"
              :severity="status.last_restore_test_ok ? 'success' : 'danger'"
            />
            <small class="text-muted"> · {{ when(status.last_restore_test_finished) }}</small>
          </span>
          <span v-else>{{ t('adminArea.backup.never') }}</span>
        </li>
        <li class="row">
          <span>{{ t('adminArea.backup.sourcesConfirmed') }}</span>
          <span>{{ when(status.sources_confirmed) }}</span>
        </li>
        <li v-if="run" class="row">
          <span>{{ label('triggers', run.trigger) }}</span>
          <span v-if="runActive(run)" class="progress">
            <ProgressBar v-if="progress !== null" :value="progress" />
            <ProgressBar v-else mode="indeterminate" class="indeterminate" />
            <small class="text-muted">{{ run.phase ? label('phases', run.phase) : t('adminArea.backup.runStates.queued') }}</small>
          </span>
          <span v-else>
            {{ label('runStates', run.state) }}
            <small v-if="run.error_message" class="error block-hint">{{ run.error_message }}</small>
          </span>
        </li>
      </ul>

      <template v-if="overview.config">
        <h4>{{ t('adminArea.backup.sectionSchedule') }}</h4>
        <form class="config" @submit.prevent="saveConfig">
          <label :for="`${uid}-hour`">
            {{ t('adminArea.backup.hour') }}
            <small class="text-muted block-hint">{{ t('adminArea.backup.hourHint') }}</small>
          </label>
          <InputNumber
            v-model="form.hour_utc"
            :input-id="`${uid}-hour`"
            :min="0"
            :max="23"
            suffix=":00 UTC"
            show-buttons
            :disabled="!canWrite"
          />
          <label :for="`${uid}-days`">
            {{ t('adminArea.backup.keepDays') }}
            <small class="text-muted block-hint">{{ t('adminArea.backup.keepDaysHint') }}</small>
          </label>
          <InputNumber v-model="form.keep_days" :input-id="`${uid}-days`" :min="3" :max="3650" show-buttons :disabled="!canWrite" />
          <label :for="`${uid}-min`">
            {{ t('adminArea.backup.keepMin') }}
            <small class="text-muted block-hint">{{ t('adminArea.backup.keepMinHint') }}</small>
          </label>
          <InputNumber v-model="form.keep_min" :input-id="`${uid}-min`" :min="3" :max="365" show-buttons :disabled="!canWrite" />
          <label :for="`${uid}-revisions`">
            {{ t('adminArea.backup.revisions') }}
            <small class="text-muted block-hint">{{ t('adminArea.backup.revisionsHint') }}</small>
          </label>
          <InputNumber
            v-model="form.pre_migration_revisions"
            :input-id="`${uid}-revisions`"
            :min="1"
            :max="100"
            show-buttons
            :disabled="!canWrite"
          />
          <label :for="`${uid}-weekday`">{{ t('adminArea.backup.restoreDay') }}</label>
          <Select
            v-model="form.restore_weekday"
            :input-id="`${uid}-weekday`"
            :aria-label="t('adminArea.backup.restoreDay')"
            :options="weekdays"
            option-label="label"
            option-value="value"
            :disabled="!canWrite"
          />
          <span v-if="canWrite" />
          <span v-if="canWrite">
            <Button type="submit" :label="t('common.save')" icon="mdi mdi-content-save" :loading="saving" :disabled="!dirty" />
          </span>
        </form>
      </template>

      <h4>{{ t('adminArea.backup.sectionProtection') }}</h4>
      <p class="field-hint">{{ t('adminArea.backup.protectionHint') }}</p>
      <ul class="rows">
        <li class="row">
          <span>{{ t('adminArea.backup.encryption') }}</span>
          <span>
            <Tag
              :value="status.encryption.enabled ? t('adminArea.backup.encrypted') : t('adminArea.backup.notEncrypted')"
              :severity="status.encryption.enabled ? 'success' : 'secondary'"
            />
            <code v-if="status.encryption.recipient"> {{ status.encryption.recipient }}</code>
          </span>
        </li>
        <li class="row">
          <span>{{ t('adminArea.backup.cloud') }}</span>
          <span class="actions">
            <template v-if="status.cloud.enabled">
              <code>{{ status.cloud.endpoint }} · {{ status.cloud.bucket }}/{{ status.cloud.prefix }}</code>
              <small v-if="status.cloud.lock_days" class="text-muted">
                {{ t('adminArea.backup.lockDays', { days: status.cloud.lock_days }) }}
              </small>
              <Button
                v-if="canWrite"
                :label="t('adminArea.backup.cloudTest')"
                icon="mdi mdi-cloud-check-outline"
                size="small"
                outlined
                :loading="testingCloud"
                @click="testCloud"
              />
            </template>
            <Tag v-else :value="t('adminArea.backup.cloudOff')" severity="secondary" />
          </span>
        </li>
      </ul>

      <template v-if="status.last_restore">
        <h4>{{ t('adminArea.backup.sectionLastRestore') }}</h4>
        <ul class="rows">
          <li class="row">
            <code>{{ status.last_restore.backup }}</code>
            <span>
              {{ label('restoreStates', status.last_restore.state) }}
              <small class="text-muted"> · {{ when(status.last_restore.finished ?? status.last_restore.started) }}</small>
              <small v-if="status.last_restore.error_message" class="error block-hint">
                {{ status.last_restore.error_message }}
              </small>
            </span>
          </li>
        </ul>
      </template>

      <h4>{{ t('adminArea.backup.sectionBackups') }}</h4>
      <DataTable :value="overview.backups" data-key="id" size="small">
        <template #empty>{{ t('adminArea.backup.noBackups') }}</template>
        <Column :header="t('adminArea.backup.created')">
          <template #body="{ data }">
            {{ when(data.created) }}
            <small class="text-muted block-hint"><code>{{ data.id }}</code></small>
          </template>
        </Column>
        <Column :header="t('adminArea.backup.kind')">
          <template #body="{ data }">
            {{ label('triggers', data.trigger) }}
            <code v-if="data.revision"> {{ data.revision }}</code>
          </template>
        </Column>
        <Column :header="t('adminArea.backup.size')">
          <template #body="{ data }">
            <span v-if="data.dump_bytes != null">{{ formatBytes(data.dump_bytes, tag) }}</span>
            <small v-if="data.files != null" class="text-muted"> · {{ t('adminArea.backup.files', { count: data.files }) }}</small>
          </template>
        </Column>
        <Column :header="t('adminArea.backup.flags')">
          <template #body="{ data }">
            <span class="flags">
              <i v-if="data.encrypted" v-tooltip.top="t('adminArea.backup.encrypted')" class="mdi mdi-lock-outline" />
              <i v-if="data.restore_tested" v-tooltip.top="t('adminArea.backup.restoreTested')" class="mdi mdi-flask-outline" />
              <i v-if="data.verified" v-tooltip.top="t('adminArea.backup.verified')" class="mdi mdi-shield-check-outline" />
              <i v-if="data.in_cloud" v-tooltip.top="t('adminArea.backup.inCloud')" class="mdi mdi-cloud-outline" />
            </span>
          </template>
        </Column>
        <Column v-if="canWrite" header="">
          <template #body="{ data }">
            <Button
              :label="t('adminArea.backup.howToRestore')"
              icon="mdi mdi-restore"
              size="small"
              text
              severity="secondary"
              @click="openRestore(data)"
            />
          </template>
        </Column>
      </DataTable>
    </template>
    <p v-else>&nbsp;</p>

    <Dialog v-model:visible="restoreVisible" modal :header="t('adminArea.backup.restoreTitle')" :style="{ width: '40rem' }">
      <div class="restore">
        <p>{{ t('adminArea.backup.restoreIntro') }}</p>
        <ol>
          <li>{{ t('adminArea.backup.restoreStep1') }}</li>
          <li>{{ t('adminArea.backup.restoreStep2') }}</li>
          <li>{{ t('adminArea.backup.restoreStep3') }}</li>
          <li>{{ t('adminArea.backup.restoreStep4') }}</li>
        </ol>
        <div v-for="variable in variables" :key="variable.name" class="variable">
          <code>{{ variable.name }}={{ variable.value }}</code>
          <Button
            v-tooltip.top="t('common.copy')"
            :aria-label="t('common.copy')"
            icon="mdi mdi-content-copy"
            size="small"
            text
            severity="secondary"
            @click="copy(`${variable.name}=${variable.value}`)"
          />
        </div>
        <p class="field-hint">{{ t('adminArea.backup.restoreHint') }}</p>
      </div>
      <template #footer>
        <Button :label="t('common.close')" @click="restoreVisible = false" />
      </template>
    </Dialog>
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

.block-hint {
  display: block;
}

.error {
  color: var(--p-red-500);
}

.actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.progress {
  display: grid;
  gap: var(--space-1);
  min-width: 14rem;
  max-width: 24rem;
}

.indeterminate {
  height: 0.4rem;
}

.config {
  display: grid;
  grid-template-columns: minmax(12rem, 1fr) auto;
  align-items: center;
  gap: var(--space-2) var(--space-4);
}

.flags {
  display: inline-flex;
  gap: var(--space-2);
  color: var(--p-text-muted-color);
}

.restore {
  display: grid;
  gap: var(--space-2);

  ol {
    margin: 0;
    padding-left: var(--space-5);
  }
}

.variable {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  padding: var(--space-1) var(--space-2);
  border-radius: var(--p-content-border-radius);
  background: var(--p-content-hover-background);

  code {
    overflow-wrap: anywhere;
  }
}
</style>
