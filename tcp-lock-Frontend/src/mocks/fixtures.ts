import type { Snapshot } from '../types/access'

export function fixtures(now: number): Snapshot {
  const at = (minutes: number) => new Date(now - minutes * 60_000).toISOString()
  const doorId = 'DOOR-001'
  const deviceId = 'SIM-001'
  return {
    door: {
      id: doorId, name: 'Cửa chính', location: 'Tầng 1 · Phòng Lab', deviceId,
      position: 'CLOSED', actuator: 'LOCKED', online: true, lastSeen: at(0), mode: 'NORMAL', dual: false,
    },
    people: [
      { id: 'an', code: 'NV-001', name: 'Nguyễn Minh An', active: true },
      { id: 'linh', code: 'NV-002', name: 'Trần Khánh Linh', active: true },
      { id: 'huy', code: 'NV-003', name: 'Lê Quốc Huy', active: false },
    ],
    fingerprints: [{ slot: 12, userId: 'an', deviceId }, { slot: 13, userId: 'linh', deviceId }],
    pins: [{ userId: 'an', doorId, updatedAt: at(30) }],
    permissions: [{ userId: 'an', doorId, allow: true }, { userId: 'linh', doorId, allow: true }],
    schedules: [{ userId: 'an', doorId, days: [1, 2, 3, 4, 5], start: '08:00', end: '18:00' }],
    temporary: [],
    events: [
      { id: 'seed1', actor: 'Nguyễn Minh An', doorId, at: at(2), result: 'GRANTED', reason: 'ACCESS_GRANTED' },
      { id: 'seed2', actor: 'Chưa xác định', doorId, at: at(13), result: 'DENIED', reason: 'UNKNOWN_FINGERPRINT' },
      { id: 'seed3', actor: 'Trần Khánh Linh', doorId, at: at(29), result: 'GRANTED', reason: 'ACCESS_GRANTED' },
    ],
    alerts: [{ id: 'alert1', title: 'Nhiều lần quét không hợp lệ', reason: 'MULTIPLE_FAILED_ATTEMPTS', at: at(13), resolved: false }],
    audit: [{ id: 'audit1', action: 'CẬP NHẬT QUYỀN', target: 'Nguyễn Minh An', at: at(44) }],
  }
}
