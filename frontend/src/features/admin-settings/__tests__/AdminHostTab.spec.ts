import { flushPromises, mount } from '@vue/test-utils'
import OpenVue from 'openvue/config'
import ToastService from 'openvue/toastservice'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { i18n } from '@/core/i18n'
import AdminHostTab from '@/features/admin-settings/components/AdminHostTab.vue'
import type { HostStatus, ReleaseStatus } from '@/features/admin-settings/api/system'

let answer: (status: HostStatus) => void = () => {}
const getReleaseStatus = vi.hoisted(() => vi.fn<() => Promise<ReleaseStatus>>())
vi.mock('@/features/admin-settings/api/system', () => ({
  getHostStatus: () => new Promise<HostStatus>((resolve) => (answer = resolve)),
  getReleaseStatus,
}))

const status = {
  app_version: '1.2.3',
  hostname: 'kitchen',
  platform: 'Linux',
  python_version: '3.13.1',
  process_start_time: '2026-11-27T08:00:00Z',
  boot_time: '2026-11-20T08:00:00Z',
  cpu_count: 4,
  cpu_percent: 12,
  load_average: [0.5, 0.4, 0.3],
  memory_percent: 40,
  memory_used_bytes: 4e9,
  memory_total_bytes: 8e9,
  disk_path: '/',
  disk_percent: 50,
  disk_used_bytes: 5e10,
  disk_total_bytes: 1e11,
  services: [{ name: 'database', status: 'ok', version: '16', latency_ms: 2, detail: null }],
} as unknown as HostStatus

const unknown: ReleaseStatus = { current_version: '1.2.3', latest_version: null, update_available: null }

async function versionReading() {
  i18n.global.locale.value = 'enGB'
  const wrapper = mount(AdminHostTab, { global: { plugins: [i18n, OpenVue, ToastService] } })
  answer(status)
  await flushPromises()
  const text = wrapper.find('.app-version').text()
  wrapper.unmount()
  return text
}

describe('AdminHostTab', () => {
  beforeEach(() => {
    getReleaseStatus.mockReset().mockResolvedValue(unknown)
  })

  it('shows skeletons in place of the readings until they arrive', async () => {
    i18n.global.locale.value = 'enGB'
    const wrapper = mount(AdminHostTab, { global: { plugins: [i18n, OpenVue, ToastService] } })
    await flushPromises()
    expect(wrapper.findAll('[data-pc-name="skeleton"]').length).toBeGreaterThan(5)
    expect(wrapper.find('[data-pc-name="progressbar"]').exists()).toBe(false)

    answer(status)
    await flushPromises()
    expect(wrapper.find('[data-pc-name="skeleton"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('1.2.3')
    expect(wrapper.findAll('[data-pc-name="progressbar"]')).toHaveLength(3)
    wrapper.unmount()
  })

  it('names the newer release beside the version', async () => {
    getReleaseStatus.mockResolvedValue({ ...unknown, latest_version: '1.3.0', update_available: true })
    expect(await versionReading()).toMatch(/^1\.2\.3\s*1\.3\.0 available$/)
  })

  it('says when the running version is the latest', async () => {
    getReleaseStatus.mockResolvedValue({ ...unknown, latest_version: '1.2.3', update_available: false })
    expect(await versionReading()).toMatch(/^1\.2\.3\s*Latest$/)
  })

  it('shows no tag while the newest release is unknown or the check fails', async () => {
    expect(await versionReading()).toBe('1.2.3')
    getReleaseStatus.mockRejectedValue(new Error('offline'))
    expect(await versionReading()).toBe('1.2.3')
  })
})
