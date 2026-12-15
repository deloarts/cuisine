/** The pure rules of the backup section: runs, their progress and the restore variables. */
import type { BackupRun } from '@/features/admin-settings/api/backups'

/** Whether Ark is still at a run, so the tab keeps asking for its progress. */
export function runActive(run: BackupRun | null | undefined): boolean {
  return run?.state === 'queued' || run?.state === 'running'
}

/**
 * The share of a run that is done, from 0 to 100, or null while Ark has not
 * counted the work yet. Files count first, since they are what a run spends
 * its time on; bytes stand in when Ark reports only those.
 */
export function runProgress(run: BackupRun): number | null {
  if (!runActive(run)) return 100
  const progress = run.progress
  if (!progress) return null
  const pairs: [number | null, number | null][] = [
    [progress.files_done, progress.files_total],
    [progress.bytes_done, progress.bytes_total],
  ]
  for (const [done, total] of pairs) {
    if (done != null && total != null && total > 0) return Math.min(100, Math.round((done / total) * 100))
  }
  return null
}

/** The time a restore request names, in UTC to the minute, such as 2026-12-12T09:30Z. */
export function restoreRequestTime(now: Date): string {
  return `${now.toISOString().slice(0, 16)}Z`
}

export interface StackVariable {
  name: string
  value: string
}

/**
 * The stack variables that start a restore of one backup: its id twice, as
 * Ark asks, the time that identifies the request, and the profile that
 * enables the one-shot restore service.
 */
export function restoreVariables(backupId: string, now: Date): StackVariable[] {
  return [
    { name: 'ARK_RESTORE_BACKUP', value: backupId },
    { name: 'ARK_RESTORE_CONFIRM', value: backupId },
    { name: 'ARK_RESTORE_REQUEST', value: restoreRequestTime(now) },
    { name: 'COMPOSE_PROFILES', value: 'ark-restore' },
  ]
}

/** The sources the newest run found much smaller than before, which an admin may confirm. */
export function shrunkSources(run: BackupRun | null | undefined): string[] {
  const ids = (run?.issues ?? []).filter((issue) => issue.code === 'source_shrunk' && issue.source).map((issue) => issue.source as string)
  return [...new Set(ids)]
}

/** Weekday names for Ark's restore test day, 1 for Monday to 7 for Sunday. */
export function weekdayName(day: number, locale: string): string {
  // 1 January 2024 was a Monday.
  return new Intl.DateTimeFormat(locale, { weekday: 'long', timeZone: 'UTC' }).format(new Date(Date.UTC(2024, 0, day)))
}
