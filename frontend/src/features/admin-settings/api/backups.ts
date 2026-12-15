/** The backups of the admin area, through Ark, the backup sidecar. */
import type { Schemas } from '@/core/api/generated'
import { webApi } from '@/core/api/webRequest'

export type Backups = Schemas['BackupsResponse']
export type BackupConfig = Schemas['BackupConfigSchema']
export type Backup = Schemas['BackupResponse']
export type BackupRun = Schemas['RunResponse']
export type BackupRunTrigger = Schemas['RunTrigger']
export type CloudTest = Schemas['CloudTestResponse']

export const getBackups = (): Promise<Backups> => webApi.get('/admin/backups')

export const saveBackupConfig = (config: BackupConfig): Promise<BackupConfig> =>
  webApi.put('/admin/backups/config', { body: config })

export const startBackupRun = (trigger: BackupRunTrigger): Promise<BackupRun> =>
  webApi.post('/admin/backups/runs', { body: { trigger } })

export const getBackupRun = (runId: string): Promise<BackupRun> =>
  webApi.get('/admin/backups/runs/{run_id}', { path: { run_id: runId } })

export const acceptSourceShrink = (sourceId: string): Promise<unknown> =>
  webApi.post('/admin/backups/sources/{source_id}/accept-shrink', { path: { source_id: sourceId } })

export const testBackupCloud = (): Promise<CloudTest> => webApi.post('/admin/backups/cloud/test')
