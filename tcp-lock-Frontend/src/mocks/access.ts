import type { AccessService, Alert, Command, Event, Mode, Outcome, Person, Snapshot } from '../types/access'
import { defaultOperating, type OperatingSettings } from '../types/access'
import { fixtures } from './fixtures'

export class MockAccess implements AccessService {
  private state: Snapshot = { ...fixtures(Date.now()), operating: { settings: { ...defaultOperating }, revision: 1, applied: true } }
  private seenOpen = false
  private listeners = new Set<() => void>()
  private actuator: Snapshot['door']['actuator'] = 'LOCKED'
  private relock?: ReturnType<typeof setTimeout>
  private doorAlert?: ReturnType<typeof setTimeout>
  private failures: number[] = []
  private commandOutcome: Outcome = 'success'
  private enrollmentOutcome: Outcome = 'success'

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

  private event(actor: string, result: Event['result'], reason: string) {
    this.patch({ events: [{
      id: crypto.randomUUID(), at: this.at(), doorId: this.state.door.id, actor, result, reason,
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
      }, this.state.operating!.settings.door_open_alarm_seconds * 1000)
      if (this.actuator === 'UNLOCKED') { this.seenOpen = true; clearTimeout(this.relock) }
    } else {
      if (this.actuator === 'UNLOCKED' && this.seenOpen) this.scheduleLock(1500)
      this.patch({ alerts: this.state.alerts.map(alert => alert.reason === 'DOOR_LEFT_OPEN' ? { ...alert, resolved: true } : alert) })
    }
  }

  private remoteBlock() {
    const { door } = this.state
    if (!door.online) return 'DEVICE_OFFLINE'
    if (door.cooldownUntil && Date.parse(door.cooldownUntil) > Date.now()) return 'DEVICE_LOCKOUT'
    if (door.mode === 'LOCKDOWN') return 'LOCKDOWN_ACTIVE'
    if (door.dual || door.mode === 'ELEVATED') return 'SECOND_APPROVER_REQUIRED'
    return undefined
  }

  private actuate() {
    clearTimeout(this.relock)
    this.actuator = 'UNLOCKED'
    this.patch({ door: { ...this.state.door, actuator: this.actuator } })
    this.seenOpen = this.state.door.position === 'OPEN'
    if (!this.seenOpen) this.scheduleLock(this.state.operating!.settings.relock_if_not_open_seconds * 1000)
  }

  private scheduleLock(delay: number) {
    clearTimeout(this.relock)
    this.relock = setTimeout(() => {
      if (this.state.door.position === 'OPEN') return
      this.actuator = 'LOCKED'
      if (this.state.door.online) this.patch({ door: { ...this.state.door, actuator: this.actuator } })
    }, delay)
  }

  saveOperating(settings: OperatingSettings) {
    this.patch({ operating: { settings, revision: this.state.operating!.revision + 1, applied: this.state.door.online } })
    this.audit('OPERATING_POLICY_CHANGED', JSON.stringify(settings))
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
    if (slot === 0) {
      slot = 1
      while (this.state.fingerprints.some(fp => fp.slot === slot)) slot += 1
    }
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
    const code = person.code?.trim().toUpperCase() || person.id.replaceAll('-', '').toUpperCase()
    const name = person.name.trim()
    if (!name) throw new Error('Nhập họ tên người dùng.')
    if (this.state.people.some(item => item.code === code && item.id !== person.id)) throw new Error('Mã người dùng đã tồn tại.')
    this.patch({ people: [...this.state.people.filter(item => item.id !== person.id), { ...person, code, name }].sort((a, b) => a.name.localeCompare(b.name)) })
    this.audit('LƯU NGƯỜI DÙNG', name)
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

  private scanBlock(person: Person | undefined, now: number) {
    const { door } = this.state
    if (door.cooldownUntil && Date.parse(door.cooldownUntil) > now) return 'DEVICE_LOCKOUT'
    if (door.mode === 'LOCKDOWN') return 'LOCKDOWN_ACTIVE'
    if (!person) return 'UNKNOWN_FINGERPRINT'
    if (!person.active) return 'USER_DISABLED'
    return undefined
  }

  scan(slot: number) {
    const { door, fingerprints, people, approval } = this.state
    if (!door.online) return
    const now = Date.now()
    const person = people.find(item => item.id === fingerprints.find(fp => fp.deviceId === door.deviceId && fp.slot === slot)?.userId)
    if (slot > 0) this.failures = []
    const deny = this.scanBlock(person, now)
    if (deny || !person) {
      this.event(person?.name ?? 'Chưa xác định', 'DENIED', deny ?? 'UNKNOWN_FINGERPRINT')
      if (slot === 0 && deny !== 'DEVICE_LOCKOUT') {
        this.failures.push(now)
        if (this.failures.length === 5) this.alert('Nhiều lần quét không hợp lệ', 'MULTIPLE_FAILED_ATTEMPTS')
        const settings = this.state.operating!.settings
        if (settings.failed_scan_lockout_threshold && this.failures.length >= settings.failed_scan_lockout_threshold) {
          this.patch({ door: { ...door, cooldownUntil: new Date(now + settings.failed_scan_cooldown_seconds * 1000).toISOString() } })
          this.failures = []
        }
      }
      return
    }
    let actor = person.name
    if (door.dual || door.mode === 'ELEVATED') {
      const first = approval && people.find(item => item.id === approval.userId)
      if (!approval || approval.expiry <= now || !first || this.scanBlock(first, now)) {
        const pending = { userId: person.id, expiry: now + this.state.operating!.settings.dual_approval_window_seconds * 1000 }
        this.patch({ approval: pending })
        this.event(actor, 'PENDING', 'SECOND_APPROVER_REQUIRED')
        setTimeout(() => {
          if (this.state.approval !== pending) return
          this.patch({ approval: undefined })
          this.event(actor, 'DENIED', 'DUAL_APPROVAL_TIMEOUT')
        }, this.state.operating!.settings.dual_approval_window_seconds * 1000)
        return
      }
      if (first.id === person.id) {
        this.event(actor, 'PENDING', 'SECOND_APPROVER_REQUIRED')
        return
      }
      actor = first.name + ' + ' + person.name
      this.patch({ approval: undefined })
    }
    this.failures = []
    this.event(actor, 'GRANTED', 'ACCESS_GRANTED')
    this.actuate()
  }
}
