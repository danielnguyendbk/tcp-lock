import type { OperatingSettings } from '../types/access'
import type { AccessService, Event, LogFilters, Mode, Person, Snapshot } from '../types/access'

class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message)
  }
}

export class ApiAccess implements AccessService {
  private snapshot: Snapshot | null = null
  private account: string | null = null
  private listeners = new Set<() => void>()
  private revision = 0
  private socket?: WebSocket
  private reconnect?: number
  private realtime = false

  read = () => this.snapshot
  subscribe = (listener: () => void) => {
    this.listeners.add(listener)
    return () => { this.listeners.delete(listener) }
  }

  private async request<T>(path: string, method = 'GET', body?: unknown, signal?: AbortSignal): Promise<T> {
    const response = await fetch('/api' + path, {
      method, body: body === undefined ? undefined : JSON.stringify(body),
      signal, credentials: 'same-origin', cache: 'no-store',
      headers: { 'Content-Type': 'application/json', 'X-TCP-Lock-Request': 'web' },
    })
    if (!response.ok) {
      if (response.status === 401 && path !== '/auth/login') this.clear()
      const error = await response.json().catch(() => ({})) as { detail?: unknown }
      throw new ApiError(response.status, typeof error.detail === 'string' ? error.detail : 'Máy chủ chưa xử lý được yêu cầu.')
    }
    return response.status === 204 ? undefined as T : await response.json() as T
  }

  private publish(snapshot: Snapshot | null) {
    this.snapshot = snapshot
    this.listeners.forEach(listener => listener())
  }

  private clear() {
    this.revision += 1
    this.account = null
    this.realtime = false
    const socket = this.socket
    this.socket = undefined
    socket?.close()
    window.clearTimeout(this.reconnect)
    this.publish(null)
  }

  username() { return this.account }

  async restore() {
    try {
      const { username } = await this.request<{ username: string }>('/auth/me')
      this.account = username
      await this.refresh()
      this.connectRealtime()
    } catch (error) {
      if (!(error instanceof ApiError) || error.status !== 401) throw error
    }
  }

  async login(username: string, password: string) {
    const account = await this.request<{ username: string }>('/auth/login', 'POST', { username, password })
    this.account = account.username
    await this.refresh()
    this.connectRealtime()
  }

  async logout() {
    await this.request('/auth/logout', 'POST')
    this.clear()
  }

  async refresh() {
    const request = ++this.revision
    const door = import.meta.env.VITE_TCP_LOCK_DOOR_ID
    const path = door ? '/snapshot?door_id=' + encodeURIComponent(door) : '/snapshot'
    const snapshot = await this.request<Snapshot>(path)
    if (request === this.revision) this.publish({ ...snapshot, stale: !this.realtime })
  }

  private connectRealtime() {
    if (!this.account || this.socket) return
    const scheme = location.protocol === 'https:' ? 'wss:' : 'ws:'
    const socket = new WebSocket(scheme + '//' + location.host + '/api/ws')
    this.socket = socket
    socket.onmessage = event => {
      if (socket !== this.socket) return
      const message = JSON.parse(event.data) as { type: string }
      if (message.type === 'invalidate' || !this.realtime) {
        this.realtime = true
        void this.refresh().catch(() => { if (socket === this.socket) socket.close() })
      }
    }
    socket.onclose = () => {
      if (socket !== this.socket) return
      this.socket = undefined
      this.realtime = false
      if (this.snapshot) this.publish({ ...this.snapshot, stale: true })
      if (this.account) {
        this.reconnect = window.setTimeout(() => {
          void this.restore().catch(() => this.connectRealtime())
        }, 1500)
      }
    }
  }

  async savePerson({ id, code, name, active }: Person) {
    const known = this.snapshot?.people.some(person => person.id === id)
    await this.change({ action: 'SAVE_USER', user: known ? id : null, name: name || code, active })
  }

  listEvents = (filters: LogFilters, offset: number, signal: AbortSignal) => {
    const params = new URLSearchParams({ limit: '50', offset: String(offset) })
    if (filters.user.trim()) params.set('actor', filters.user.trim())
    if (filters.result) params.set('result', filters.result)
    if (filters.date) params.set('day', filters.date)
    if (filters.door) params.set('door_id', filters.door)
    return this.request<Event[]>('/logs?' + params, 'GET', undefined, signal)
  }

  private doorPath() {
    const doorId = this.snapshot?.door.id
    if (!doorId) throw new Error('Chưa tải dữ liệu cửa.')
    return '/doors/' + encodeURIComponent(doorId)
  }

  private async change(change: Record<string, unknown>) {
    const data = this.snapshot
    if (!data?.localFirst || !data.door.online || data.stale || !data.door.policyVersion)
      throw new Error('Cần khóa đã khởi tạo và đang kết nối.')
    await this.request(this.doorPath() + '/commands/local', 'POST', {
      requestId: crypto.randomUUID(), expected_revision: data.door.policyVersion, change,
    })
    await this.refresh()
  }

  async unlock() { await this.change({ action: 'REMOTE_UNLOCK' }) }
  async enroll(user: string | null, slot: number) { await this.change({ action: 'ENROLL', user, slot }) }
  async deleteFingerprint(slot: number) {
    const user = this.snapshot?.fingerprints.find(fp => fp.slot === slot)?.userId
    await this.change({ action: 'DELETE_PRINT', user, slot })
  }
  async changePin(pin_type: 'ADMIN' | 'UNLOCK', pin: string, current: string, password: string) {
    if (location.protocol !== 'https:') throw new Error('Cần HTTPS để gửi PIN.')
    await this.change({ action: 'PIN', pin_type, pin, current, password })
  }
  async resolveAlert(alert: string) { await this.change({ action: 'RESOLVE', alert }) }
  async saveOperating(settings: OperatingSettings) { await this.change({ action: 'OPERATING', settings }) }
  async setSecurity(mode: Mode, dual: boolean) { await this.change({ action: 'SECURITY', mode, dual }) }
}
