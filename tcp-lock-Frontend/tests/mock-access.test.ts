import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MockAccess } from '../src/mocks/access'

describe('Adapter mô phỏng M1', () => {
  let service: MockAccess
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-11-30T01:00:00Z'))
    service = new MockAccess()
  })
  afterEach(() => vi.useRealTimers())

  it('chỉ cập nhật chốt khi có ACK, tự khóa và giữ trạng thái cảm biến độc lập', () => {
    service.unlock()
    expect(service.read()).toMatchObject({ door: { actuator: 'LOCKED' }, command: { status: 'PENDING' } })
    vi.advanceTimersByTime(850)
    expect(service.read()).toMatchObject({ door: { actuator: 'UNLOCKED', position: 'CLOSED' }, command: { status: 'EXECUTED' } })
    service.setPosition('OPEN')
    vi.advanceTimersByTime(5000)
    expect(service.read().door).toMatchObject({ actuator: 'UNLOCKED', position: 'OPEN' })
    service.setPosition('CLOSED')
    vi.advanceTimersByTime(1499)
    expect(service.read().door.actuator).toBe('UNLOCKED')
    vi.advanceTimersByTime(1)
    expect(service.read().door.actuator).toBe('LOCKED')
    expect(service.read().audit[0].action).toBe('REMOTE_UNLOCK_BY_ADMIN')
  })

  it('hủy lệnh khi mất kết nối và không phát lại khi kết nối lại', () => {
    service.unlock()
    service.setOnline(false)
    service.setOnline(true)
    vi.advanceTimersByTime(4000)
    expect(service.read()).toMatchObject({ door: { actuator: 'LOCKED' }, command: { status: 'FAILED', reason: 'DEVICE_OFFLINE' } })
  })

  it('lệnh hết hạn không cập nhật chốt', () => {
    service.setOutcome('command', 'timeout')
    service.unlock()
    vi.advanceTimersByTime(2600)
    expect(service.read()).toMatchObject({ door: { actuator: 'LOCKED' }, command: { status: 'TIMEOUT' } })
  })

  it('đánh giá lại lockdown trước ACK', () => {
    service.unlock()
    service.setSecurity('LOCKDOWN', false)
    vi.advanceTimersByTime(850)
    expect(service.read()).toMatchObject({ door: { actuator: 'LOCKED' }, command: { status: 'DENIED', reason: 'LOCKDOWN_ACTIVE' } })
  })

  it('không tạo liên kết cho đăng ký lỗi hoặc trùng slot và chỉ liên kết sau ACK', () => {
    service.enroll('an', 13)
    expect(service.read().enrollment?.reason).toBe('DUPLICATE_SLOT')
    service.setOutcome('enrollment', 'failure')
    service.enroll('an', 14)
    vi.advanceTimersByTime(850)
    expect(service.read().fingerprints).toHaveLength(2)
    service.setOutcome('enrollment', 'success')
    service.enroll('an', 14)
    expect(service.read().fingerprints).toHaveLength(2)
    vi.advanceTimersByTime(850)
    expect(service.read().fingerprints).toContainEqual({ slot: 14, userId: 'an', deviceId: 'SIM-001' })
  })

  it('xác thực vân tay Active theo dữ liệu khóa sau 24 giờ', () => {
    vi.setSystemTime(new Date('2026-12-01T01:00:00Z'))
    service.scan(12)
    expect(service.read().events[0].result).toBe('GRANTED')
  })

  it('vô hiệu hóa user chặn vân tay đã liên kết', () => {
    const person = service.read().people.find(p => p.id === 'an')!
    service.savePerson({ ...person, active: false })
    service.scan(12)
    expect(service.read().events[0].reason).toBe('USER_DISABLED')
  })

  it('yêu cầu hai người khác nhau và chặn mở từ xa khi bật dual', () => {
    service.setSecurity('ELEVATED', false)
    service.unlock()
    expect(service.read().command?.reason).toBe('SECOND_APPROVER_REQUIRED')
    service.scan(12)
    service.scan(12)
    expect(service.read().door.actuator).toBe('LOCKED')
    service.scan(13)
    expect(service.read().events[0]).toMatchObject({ result: 'GRANTED', actor: 'Nguyễn Minh An + Trần Khánh Linh' })
    expect(service.read().approval).toBeUndefined()
  })

  it('ghi từ chối khi chờ người thứ hai quá hạn', () => {
    service.setSecurity('NORMAL', true)
    service.scan(12)
    vi.advanceTimersByTime(30000)
    expect(service.read().events[0].reason).toBe('DUAL_APPROVAL_TIMEOUT')
    expect(service.read().door.actuator).toBe('LOCKED')
  })

  it('giải quyết cảnh báo cửa mở lâu khi cảm biến đóng lại', () => {
    service.setPosition('OPEN')
    vi.advanceTimersByTime(300000)
    expect(service.read().alerts[0]).toMatchObject({ reason: 'DOOR_LEFT_OPEN', resolved: false })
    service.setPosition('CLOSED')
    expect(service.read().alerts[0].resolved).toBe(true)
  })
})
