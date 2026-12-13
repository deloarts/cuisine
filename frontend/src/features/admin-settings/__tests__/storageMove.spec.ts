import { describe, expect, it } from 'vitest'

import { moveProgress, moveRunning, shownStores, type StorageMove, type Store } from '@/features/admin-settings/storageMove'

function run(extra: Partial<StorageMove>): StorageMove {
  return {
    id: '00000000-0000-0000-0000-000000000000',
    kind: 'move',
    target: 'local',
    status: 'running',
    started_at: '2026-12-13T12:00:00Z',
    finished_at: null,
    total: 10,
    moved: 0,
    remaining: 10,
    current: null,
    failures: [],
    ...extra,
  }
}

describe('moveRunning', () => {
  it('is true only while a run is at work', () => {
    expect(moveRunning(run({}))).toBe(true)
    expect(moveRunning(run({ status: 'finished' }))).toBe(false)
    expect(moveRunning(null)).toBe(false)
  })
})

describe('moveProgress', () => {
  it('counts moved and failed files as done', () => {
    const failure = { item_id: '1', label: 'a.webp', reason: 'missing' as const }
    expect(moveProgress(run({ moved: 4, remaining: 5, failures: [failure] }))).toBe(50)
  })

  it('counts every checked file as done', () => {
    expect(moveProgress(run({ kind: 'check', target: null, moved: 3, remaining: 1 }))).toBe(75)
  })

  it('is complete once the run ended or nothing is left', () => {
    expect(moveProgress(run({ status: 'superseded' }))).toBe(100)
    expect(moveProgress(run({ remaining: 0 }))).toBe(100)
  })
})

describe('shownStores', () => {
  it('hides an unconfigured store unless it still holds files', () => {
    const stores: Store[] = [
      { provider: 'postgres', files: 2, bytes: 10, configured: true, usable: true },
      { provider: 'local', files: 0, bytes: 0, configured: true, usable: true },
      { provider: 's3', files: 0, bytes: 0, configured: false, usable: false },
    ]
    expect(shownStores(stores).map((store) => store.provider)).toEqual(['postgres', 'local'])
    stores[2] = { ...stores[2]!, files: 1 }
    expect(shownStores(stores).map((store) => store.provider)).toContain('s3')
  })
})
