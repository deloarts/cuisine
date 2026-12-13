/** The progress of the storage switch's background runs, for the Storage and backup tab. */
import type { Schemas } from '@/core/api/generated'

export type StorageMove = Schemas['StorageMoveResponse']
export type Store = Schemas['StoreResponse']

/** Whether a move or check is still at work, so the tab keeps asking for its progress. */
export function moveRunning(move: StorageMove | null | undefined): boolean {
  return move?.status === 'running'
}

/**
 * The share of a run that is done, from 0 to 100. For a move, files uploaded
 * while it ran count towards what is left, so the total is what was moved or
 * failed plus what remains, not the count from the start. A check counts
 * every file it read, failed or not, as done.
 */
export function moveProgress(move: StorageMove): number {
  if (move.status !== 'running') return 100
  const done = move.kind === 'check' ? move.moved : move.moved + move.failures.length
  const total = done + move.remaining
  if (total === 0) return 100
  return Math.min(100, Math.round((done / total) * 100))
}

/** The stores the tab lists: the configured ones, and any other that still holds files. */
export function shownStores(stores: Store[]): Store[] {
  return stores.filter((store) => store.configured || store.files > 0)
}
