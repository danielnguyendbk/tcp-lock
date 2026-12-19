export type Mode = 'NORMAL' | 'ELEVATED' | 'LOCKDOWN'
export type Outcome = 'success' | 'failure' | 'timeout'
export type Status = 'PENDING' | 'ACCEPTED' | 'EXECUTED' | 'FAILED' | 'TIMEOUT' | 'DENIED'
export interface Command {
  id: string
  status: Status
  expiresAt: number
  reason?: string | null
}
export interface Door {
  id: string
  name: string
  location: string
  deviceId: string
  position: 'OPEN' | 'CLOSED' | null
  actuator: 'LOCKED' | 'UNLOCKED' | null
  online: boolean
  lastSeen: string | null
  mode: Mode | null
  dual: boolean
  cooldownUntil?: string | null
  firmware?: string | null
  virtual?: boolean
  policyVersion?: number | null
  sensorOk?: boolean | null
  actuatorOk?: boolean | null
}
export interface Person { id: string; code?: string; name: string; active: boolean }
export interface Fingerprint { slot: number; userId: string | null; deviceId: string }
export interface Event {
  id: string
  at: string | null
  actor: string
  doorId: string
  result: 'GRANTED' | 'DENIED' | 'PENDING' | 'ERROR'
  reason: string
  method?: string
  sequence?: number
  approverIds?: string[]
  source?: 'ONLINE' | 'OFFLINE'
}
export interface Evidence { eventId: string; reason: string; at: string | null; weight: number }
export interface Risk { at: string | null; level: 'LOW' | 'MEDIUM' | 'HIGH'; score: number; evidence: Evidence[] }
export interface Alert { id: string; title: string; reason: string; at: string | null; resolved: boolean; evidence?: Evidence[] }
export interface SecuritySettings { mode: Mode; dual: boolean }
export type AuditSettings = OperatingSettings | SecuritySettings
export interface Audit { id: string; at: string | null; action: string; target: string; actor?: string; details?: { old?: AuditSettings; new?: AuditSettings; revision?: number; source?: string } | null }
export interface LogFilters { user: string; result: string; date: string; door: string }
export interface OperatingSettings {
  door_open_alarm_seconds: number
  failed_scan_lockout_threshold: 5 | 10 | 15 | 20 | null
  failed_scan_cooldown_seconds: number
  relock_if_not_open_seconds: number
  dual_approval_window_seconds: number
}
export const defaultOperating: OperatingSettings = {
  door_open_alarm_seconds: 300, failed_scan_lockout_threshold: 5,
  failed_scan_cooldown_seconds: 15, relock_if_not_open_seconds: 5,
  dual_approval_window_seconds: 30,
}
export interface Snapshot {
  historyLoss?: number
  unsynced?: number
  change?: Command | null
  localFirst?: boolean
  operating?: { settings: OperatingSettings; revision: number; applied: boolean }
  door: Door
  people: Person[]
  fingerprints: Fingerprint[]
  events: Event[]
  alerts: Alert[]
  audit: Audit[]
  today?: { total: number; granted: number; denied: number }
  stale?: boolean
  command?: Command | null
  enrollment?: Command | null
  deletion?: Command | null
  approval?: { userId: string; expiry: number } | null
  risk?: Risk | null
}
export interface AccessService {
  read(): Snapshot | null
  subscribe(listener: () => void): () => void
  unlock(): void | Promise<void>
  enroll(userId: string | null, slot: number): void | Promise<void>
  deleteFingerprint?(slot: number): Promise<void>
  changePin?(kind: 'ADMIN' | 'UNLOCK', pin: string, current: string, password: string): Promise<void>
  savePerson(person: Person): void | Promise<void>
  refresh?(): Promise<void>
  listEvents?(filters: LogFilters, offset: number, signal: AbortSignal): Promise<Event[]>
  resolveAlert(id: string): void | Promise<void>
  saveOperating(settings: OperatingSettings): void | Promise<void>
  setSecurity(mode: Mode, dual: boolean): void | Promise<void>
}
