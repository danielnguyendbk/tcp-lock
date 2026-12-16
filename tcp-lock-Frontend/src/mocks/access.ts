import type { AccessService, Alert, Command, Event, Mode, Outcome, Person, Schedule, Snapshot } from '../types/access'
import { clock } from '../services/time'
import { fixtures } from './fixtures'

export class MockAccess implements AccessService {
  private state = fixtures(Date.now())
  private listeners = new Set<() => void>()
  private actuator: Snapshot['door']['actuator'] = 'LOCKED'
  private relock?: ReturnType<typeof setTimeout>
  private doorAlert?: ReturnType<typeof setTimeout>
  private failures: number[] = []
  private commandOutcome: Outcome = 'success'
  private enrollmentOutcome: Outcome = 'success'
  private pinSecrets = new Map<string, string>([['an', '1234']])

  read = () => this.state
  subscribe = (listener: () => void) => {
    this.listeners.add(listener)
    return () => { this.listeners.delete(listener) }
  }

  private patch(update: Partial<Snapshot>) {
    this.state = { ...this.state, ...update }
    this.listeners.forEach(listener => listener())
  }

  private at() { return new Date().toISOString() }
  private audit(action: string, target: string) {
    this.patch({ audit: [{ id: crypto.randomUUID(), at: this.at(), action, target }, ...this.state.audit] })
  }

  private event(actor: string, result: Event['result'], reason: string, authMethod: Event['authMethod'] = 'FINGERPRINT') {
    this.patch({ events: [{
      id: crypto.randomUUID(), at: this.at(), doorId: this.state.door.id, actor, result, reason, authMethod,
    }, ...this.state.events] })
  }

  private alert(title: string, reason: string) {
    if (this.state.alerts.some(item => item.reason === reason && !item.resolved)) return
    const alert: Alert = { id: crypto.randomUUID(), at: this.at(), title, reason, resolved: false }
    this.patch({ alerts: [alert, ...this.state.alerts] })
  }

  heartbeat() {
    if (this.state.door.online) this.patch({ door: { ...this.state.door, lastSeen: this.at() } })
  }

  setOnline(online: boolean) {
    const { door, command, enrollment } = this.state
    if (door.online === online) return
    this.patch({
      door: online ? { ...door, online, actuator: this.actuator, lastSeen: this.at() } : { ...door, online },
      approval: undefined,
      command: !online && command?.status === 'PENDING' ? { ...command, status: 'FAILED', reason: 'DEVICE_OFFLINE' } : command,
      enrollment: !online && enrollment?.status === 'PENDING' ? { ...enrollment, status: 'FAILED', reason: 'DEVICE_OFFLINE' } : enrollment,
    })
  }

  getOutcome(kind: 'command' | 'enrollment') {
    return kind === 'command' ? this.commandOutcome : this.enrollmentOutcome
  }

  setOutcome(kind: 'command' | 'enrollment', outcome: Outcome) {
    if (kind === 'command') this.commandOutcome = outcome
    else this.enrollmentOutcome = outcome
  }

  setPosition(position: Snapshot['door']['position']) {
    if (!this.state.door.online || this.state.door.position === position) return
    clearTimeout(this.doorAlert)
    this.patch({ door: { ...this.state.door, position } })
    if (position === 'OPEN') {
      this.doorAlert = setTimeout(() => {
        if (this.state.door.online) this.alert('Cửa mở quá lâu', 'DOOR_LEFT_OPEN')
      }, 20_000)
    } else {
      this.patch({ alerts: this.state.alerts.map(alert => alert.reason === 'DOOR_LEFT_OPEN' ? { ...alert, resolved: true } : alert) })
    }
  }

  private remoteBlock() {
    const { door } = this.state
    if (!door.online) return 'DEVICE_OFFLINE'
    if (door.mode === 'LOCKDOWN') return 'LOCKDOWN_ACTIVE'
    if (door.dual || door.mode === 'ELEVATED') return 'SECOND_APPROVER_REQUIRED'
    return undefined
  }

  private actuate() {
    clearTimeout(this.relock)
    this.actuator = 'UNLOCKED'
    this.patch({ door: { ...this.state.door, actuator: this.actuator } })
    this.relock = setTimeout(() => {
      this.actuator = 'LOCKED'
      if (this.state.door.online) this.patch({ door: { ...this.state.door, actuator: this.actuator } })
    }, 5_000)
  }

  private request(
    field: 'command' | 'enrollment', outcome: Outcome, initialBlock: string | undefined,
    validate: () => string | undefined, execute: () => void,
  ) {
    if (this.state[field]?.status === 'PENDING') return
    const command: Command = { id: crypto.randomUUID(), status: initialBlock ? 'DENIED' : 'PENDING', reason: initialBlock, expiresAt: Date.now() + 2600 }
    this.patch({ [field]: command })
    if (initialBlock) return
    setTimeout(() => {
      const current = this.state[field]
      if (current?.id !== command.id || current.status !== 'PENDING') return
      const expired = outcome === 'timeout' || Date.now() >= command.expiresAt
      const denied = validate()
      const reason = expired ? 'ACK_TIMEOUT' : denied ?? (outcome === 'failure' ? 'DEVICE_ERROR' : undefined)
      this.patch({ [field]: { ...command, status: expired ? 'TIMEOUT' : denied ? 'DENIED' : reason ? 'FAILED' : 'EXECUTED', reason } })
      if (!reason) execute()
    }, outcome === 'timeout' ? 2600 : 850)
  }

  unlock() {
    if (this.state.command?.status === 'PENDING') return
    this.audit('YÊU CẦU MỞ KHÓA', this.state.door.name)
    this.request('command', this.commandOutcome, this.remoteBlock(), () => this.remoteBlock(), () => {
      this.actuate()
      this.audit('REMOTE_UNLOCK_BY_ADMIN', this.state.door.name)
    })
  }

  enroll(userId: string, slot: number) {
    const validate = () => {
      const { door, people, fingerprints } = this.state
      if (!door.online) return 'DEVICE_OFFLINE'
      if (!people.some(person => person.id === userId && person.active)) return 'USER_DISABLED'
      if (!Number.isSafeInteger(slot) || slot < 1) return 'INVALID_SLOT'
      if (fingerprints.some(fp => fp.slot === slot && fp.deviceId === door.deviceId)) return 'DUPLICATE_SLOT'
      return undefined
    }
    this.request('enrollment', this.enrollmentOutcome, validate(), validate, () => {
      this.patch({ fingerprints: [...this.state.fingerprints, { slot, userId, deviceId: this.state.door.deviceId }] })
      this.audit('LIÊN KẾT VÂN TAY', String(slot))
    })
  }

  savePerson(person: Person) {
    const code = person.code.trim().toUpperCase()
    const name = person.name.trim()
    if (!code || !name) throw new Error('Nhập mã và họ tên người dùng.')
    if (this.state.people.some(item => item.code === code && item.id !== person.id)) throw new Error('Mã người dùng đã tồn tại.')
    this.patch({ people: [...this.state.people.filter(item => item.id !== person.id), { ...person, code, name }].sort((a, b) => a.code.localeCompare(b.code)) })
    this.audit('LƯU NGƯỜI DÙNG', name)
  }

  savePermission(userId: string, allow: boolean) {
    if (!this.state.people.some(person => person.id === userId)) throw new Error('Chọn người dùng hiện có.')
    this.patch({ permissions: [...this.state.permissions.filter(item => item.userId !== userId), { userId, doorId: this.state.door.id, allow }] })
    this.audit(allow ? 'CẤP QUYỀN' : 'TỪ CHỐI QUYỀN', userId)
  }

  saveSchedule(schedule: Schedule) {
    if (!this.state.permissions.some(item => item.userId === schedule.userId && item.doorId === schedule.doorId && item.allow)) throw new Error('Người dùng cần có quyền vào cửa.')
    if (!schedule.days.length || !schedule.start || schedule.start >= schedule.end) throw new Error('Chọn ngày và nhập giờ kết thúc sau giờ bắt đầu.')
    this.patch({ schedules: [...this.state.schedules.filter(item => item.userId !== schedule.userId), schedule] })
    this.audit('LƯU LỊCH TRUY CẬP', schedule.userId)
  }

  saveTemporary(userId: string, start: string, end: string) {
    if (!this.state.people.some(person => person.id === userId && person.active) ||
      (!this.state.fingerprints.some(fp => fp.userId === userId) && !(this.state.pins ?? []).some(pin => pin.userId === userId))) {
      throw new Error('Chọn người dùng đang hoạt động và có vân tay hoặc mã PIN.')
    }
    if (!Number.isFinite(Date.parse(start)) || !(Date.parse(start) < Date.parse(end))) throw new Error('Thời điểm hết hạn phải sau lúc bắt đầu.')
    this.patch({ temporary: [...this.state.temporary, { id: crypto.randomUUID(), userId, start, end, revoked: false }] })
    this.audit('CẤP QUYỀN TẠM THỜI', userId)
  }

  savePin(userId: string, pin: string) {
    const trimmed = pin.trim()
    if (!this.state.people.some(person => person.id === userId && person.active)) throw new Error('Chọn người dùng đang hoạt động.')
    if (!/^\d{4,8}$/.test(trimmed)) throw new Error('Mã PIN phải gồm 4–8 chữ số.')
    for (const [owner, existing] of this.pinSecrets.entries()) {
      if (owner !== userId && existing === trimmed) throw new Error('Mã PIN này đã được người khác sử dụng.')
    }
    this.pinSecrets.set(userId, trimmed)
    const rest = (this.state.pins ?? []).filter(item => item.userId !== userId)
    this.patch({ pins: [...rest, { userId, doorId: this.state.door.id, updatedAt: this.at() }] })
    this.audit('PIN_SET', userId)
  }

  removePin(userId: string) {
    this.pinSecrets.delete(userId)
    this.patch({ pins: (this.state.pins ?? []).filter(item => item.userId !== userId) })
    this.audit('PIN_REMOVED', userId)
  }

  revokeTemporary(id: string) {
    this.patch({ temporary: this.state.temporary.map(grant => grant.id === id ? { ...grant, revoked: true } : grant) })
    this.audit('THU HỒI QUYỀN TẠM THỜI', id)
  }

  resolveAlert(id: string) {
    const alert = this.state.alerts.find(item => item.id === id)
    if (!alert || alert.resolved || (alert.reason === 'DOOR_LEFT_OPEN' && this.state.door.position === 'OPEN')) return
    this.patch({ alerts: this.state.alerts.map(item => item.id === id ? { ...item, resolved: true } : item) })
    this.audit('XỬ LÝ CẢNH BÁO', alert.reason)
  }

  setSecurity(mode: Mode, dual: boolean) {
    this.patch({ door: { ...this.state.door, mode, dual }, approval: undefined })
    this.audit('ĐỔI CHÍNH SÁCH BẢO MẬT', mode + (dual ? ' · DUAL_APPROVAL' : ''))
  }

  private scanBlock(person: Person | undefined, now: number, unknownReason = 'UNKNOWN_FINGERPRINT') {
    const { door, permissions, schedules, temporary } = this.state
    if (door.mode === 'LOCKDOWN') return 'LOCKDOWN_ACTIVE'
    if (!person) return unknownReason
    if (!person.active) return 'USER_DISABLED'
    const permission = permissions.find(item => item.userId === person.id)
    if (permission?.allow === false) return 'NO_PERMISSION'
    const grants = temporary.filter(item => item.userId === person.id && !item.revoked)
    if (door.mode === 'NORMAL' && grants.some(item => Date.parse(item.start) <= now && now <= Date.parse(item.end))) return undefined
    if (!permission?.allow) return grants.some(item => now > Date.parse(item.end)) ? 'TEMP_ACCESS_EXPIRED' : 'NO_PERMISSION'
    const rules = schedules.filter(item => item.userId === person.id)
    const day = new Date(now + 7 * 3_600_000).getUTCDay()
    const time = clock.format(now)
    if (rules.length && !rules.some(rule => rule.days.includes(day) && rule.start <= time && time < rule.end)) return 'OUTSIDE_SCHEDULE'
    return undefined
  }

  private authorizePerson(person: Person | undefined, unknownReason: string, authMethod: Event['authMethod']) {
    const { door, people, approval } = this.state
    if (!door.online) return
    const now = Date.now()
    const deny = this.scanBlock(person, now, unknownReason)
    if (deny || !person) {
      this.event(person?.name ?? 'Chưa xác định', 'DENIED', deny ?? unknownReason, authMethod)
      this.failures = [...this.failures.filter(at => now - at < 60_000), now]
      if (this.failures.length >= 3) this.alert('Nhiều lần quét không hợp lệ', 'MULTIPLE_FAILED_ATTEMPTS')
      return
    }
    let actor = person.name
    if (door.dual || door.mode === 'ELEVATED') {
      const first = approval && people.find(item => item.id === approval.userId)
      if (!approval || approval.expiry <= now || !first || this.scanBlock(first, now)) {
        const pending = { userId: person.id, expiry: now + 30_000 }
        this.patch({ approval: pending })
        this.event(actor, 'PENDING', 'SECOND_APPROVER_REQUIRED', authMethod)
        setTimeout(() => {
          if (this.state.approval !== pending) return
          this.patch({ approval: undefined })
          this.event(actor, 'DENIED', 'DUAL_APPROVAL_TIMEOUT', authMethod)
        }, 30_000)
        return
      }
      if (first.id === person.id) {
        this.event(actor, 'PENDING', 'SECOND_APPROVER_REQUIRED', authMethod)
        return
      }
      actor = first.name + ' + ' + person.name
      this.patch({ approval: undefined })
    }
    this.failures = []
    this.event(actor, 'GRANTED', 'ACCESS_GRANTED', authMethod)
    this.actuate()
  }

  scan(slot: number) {
    const { door, fingerprints, people } = this.state
    const person = people.find(item => item.id === fingerprints.find(fp => fp.deviceId === door.deviceId && fp.slot === slot)?.userId)
    this.authorizePerson(person, 'UNKNOWN_FINGERPRINT', 'FINGERPRINT')
  }

  submitPin(pin: string) {
    const trimmed = pin.trim()
    if (!/^\d{4,8}$/.test(trimmed)) throw new Error('Mã PIN phải gồm 4–8 chữ số.')
    let matchedUserId: string | undefined
    for (const [owner, secret] of this.pinSecrets.entries()) {
      if (secret === trimmed) { matchedUserId = owner; break }
    }
    const person = matchedUserId ? this.state.people.find(item => item.id === matchedUserId) : undefined
    this.authorizePerson(person, 'UNKNOWN_PIN', 'PIN')
  }
}
