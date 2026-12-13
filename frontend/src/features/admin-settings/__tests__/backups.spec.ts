import { describe, expect, it } from 'vitest'

import type { BackupRun } from '@/features/admin-settings/api/backups'
import {
  restoreRequestTime,
  restoreVariables,
  runActive,
  runProgress,
  shrunkSources,
  weekdayName,
} from '@/features/admin-settings/backups'

function run(overrides: Partial<BackupRun> = {}): BackupRun {
  return {
    id: '2026-12-13T03:00:00Z',
    trigger: 'manual',
    state: 'running',
    phase: 'copying',
    started: null,
    finished: null,
    error_code: null,
    error_message: null,
    files_total: null,
    files_new: null,
    dump_bytes: null,
    restore_test: null,
    cloud: null,
    issues: [],
    progress: null,
    ...overrides,
  }
}

describe('backup runs', () => {
  it('knows an active run', () => {
    expect(runActive(run({ state: 'queued' }))).toBe(true)
    expect(runActive(run({ state: 'succeeded' }))).toBe(false)
    expect(runActive(null)).toBe(false)
  })

  it('counts files first, bytes otherwise', () => {
    const progress = { source: 'local', files_done: 1, files_total: 4, bytes_done: 9, bytes_total: 10, estimate: false }
    expect(runProgress(run({ progress }))).toBe(25)
    expect(runProgress(run({ progress: { ...progress, files_total: null } }))).toBe(90)
    expect(runProgress(run())).toBeNull()
    expect(runProgress(run({ state: 'failed' }))).toBe(100)
  })

  it('lists each shrunk source once', () => {
    const issues = [
      { code: 'source_shrunk', message: 'x', source: 'local' },
      { code: 'source_shrunk', message: 'y', source: 'local' },
      { code: 'source_unreachable', message: 'z', source: 's3' },
    ]
    expect(shrunkSources(run({ issues }))).toEqual(['local'])
  })
})

describe('restore variables', () => {
  it('names the backup twice and the request time in UTC', () => {
    const now = new Date(Date.UTC(2026, 11, 12, 9, 30, 41))
    expect(restoreRequestTime(now)).toBe('2026-12-12T09:30Z')
    expect(restoreVariables('b1', now)).toEqual([
      { name: 'ARK_RESTORE_BACKUP', value: 'b1' },
      { name: 'ARK_RESTORE_CONFIRM', value: 'b1' },
      { name: 'ARK_RESTORE_REQUEST', value: '2026-12-12T09:30Z' },
      { name: 'COMPOSE_PROFILES', value: 'ark-restore' },
    ])
  })

  it('names the weekdays from Monday', () => {
    expect(weekdayName(1, 'en')).toBe('Monday')
    expect(weekdayName(7, 'en')).toBe('Sunday')
  })
})
