export type Mode = 'NORMAL' | 'ELEVATED' | 'LOCKDOWN'
export type Outcome = 'success' | 'failure' | 'timeout'
export type Status = 'PENDING' | 'EXECUTED' | 'FAILED' | 'TIMEOUT' | 'DENIED'
export interface Command {
  id: string
  kind?: string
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
export interface Person { id: string; code: string; name: string; active: boolean }
export interface Fingerprint { slot: number; userId: string; deviceId: string }
export interface PinRecord { userId: string; doorId: string; updatedAt: string }
export interface Permission { userId: string; doorId: string; allow: boolean }
export interface Schedule { id?: string; userId: string; doorId: string; days: number[]; start: string; end: string }
export interface Temporary { id: string; userId: string; start: string; end: string; revoked: boolean }
export interface Event {
  id: string
  at: string
  actor: string
  doorId: string
  result: 'GRANTED' | 'DENIED' | 'PENDING' | 'ERROR'
  reason: string
  authMethod?: 'FINGERPRINT' | 'PIN'
  approverIds?: string[]
  source?: 'ONLINE' | 'OFFLINE'
}
export interface Evidence { eventId: string; reason: string; at: string; weight: number }
export interface Risk { at: string; level: 'LOW' | 'MEDIUM' | 'HIGH'; score: number; evidence: Evidence[] }
export interface Alert { id: string; title: string; reason: string; at: string; resolved: boolean; evidence?: Evidence[] }
export interface Audit { id: string; at: string; action: string; target: string; actor?: string }
export interface LogFilters { user: string; result: string; date: string; door: string }
export interface Snapshot {
  door: Door
  people: Person[]
  fingerprints: Fingerprint[]
  pins?: PinRecord[]
  permissions: Permission[]
  schedules: Schedule[]
  temporary: Temporary[]
  events: Event[]
  alerts: Alert[]
  audit: Audit[]
  today?: { total: number; granted: number; denied: number }
  stale?: boolean
  command?: Command | null
  enrollment?: Command | null
  approval?: { userId: string; expiry: number } | null
  risk?: Risk | null
}
export interface AccessService {
  read(): Snapshot | null
  subscribe(listener: () => void): () => void
  unlock(): void | Promise<void>
  deleteFingerprint?(slot: number): Promise<void>
  lock?(): Promise<void>
  enroll(userId: string, slot: number): void | Promise<void>
  savePin?(userId: string, pin: string): void | Promise<void>
  removePin?(userId: string): void | Promise<void>
  savePerson(person: Person): void | Promise<void>
  savePermission(userId: string, allow: boolean): void | Promise<void>
  saveSchedule(schedule: Schedule): void | Promise<void>
  removePermission?(userId: string): Promise<void>
  removeSchedule?(id: string): Promise<void>
  refresh?(): Promise<void>
  listEvents?(filters: LogFilters, offset: number, signal: AbortSignal): Promise<Event[]>
  saveTemporary(userId: string, start: string, end: string): void | Promise<void>
  revokeTemporary(id: string): void | Promise<void>
  resolveAlert(id: string): void | Promise<void>
  setSecurity(mode: Mode, dual: boolean): void | Promise<void>
}
