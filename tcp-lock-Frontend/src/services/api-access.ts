import type { AccessService, Event, LogFilters, Mode, Person, Schedule, Snapshot } from '../types/access'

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
    await this.request(known ? '/users/' + id : '/users', known ? 'PUT' : 'POST', { code, name, active })
    await this.refresh()
  }

  async savePermission(userId: string, allow: boolean) {
    await this.request(this.permissionPath(userId), 'PUT', { allow })
    await this.refresh()
  }

  async removePermission(userId: string) {
    await this.request(this.permissionPath(userId), 'DELETE')
    await this.refresh()
  }

  async saveSchedule({ id, userId, days, start, end }: Schedule) {
    const path = id ? '/schedules/' + id : this.permissionPath(userId) + '/schedules'
    await this.request(path, id ? 'PUT' : 'POST', { days, start, end })
    await this.refresh()
  }

  async removeSchedule(id: string) {
    await this.request('/schedules/' + id, 'DELETE')
    await this.refresh()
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

  private permissionPath(userId: string) {
    return this.doorPath() + '/permissions/' + encodeURIComponent(userId)
  }

  async unlock() {
    await this.request(this.doorPath() + '/commands/unlock', 'POST', { requestId: crypto.randomUUID() })
    await this.refresh()
  }

  async lock() {
    await this.request(this.doorPath() + '/commands/lock', 'POST', { requestId: crypto.randomUUID() })
    await this.refresh()
  }

  async enroll(userId: string, slot: number) {
    await this.request(this.doorPath() + '/commands/enroll', 'POST', { requestId: crypto.randomUUID(), userId, fingerprintId: slot })
    await this.refresh()
  }

  async deleteFingerprint(slot: number) {
    await this.request(this.doorPath() + '/commands/delete-fingerprint', 'POST', {
      requestId: crypto.randomUUID(), fingerprintId: slot,
    })
    await this.refresh()
  }

  async savePin(userId: string, pin: string) {
    await this.request(this.doorPath() + '/pins/' + encodeURIComponent(userId), 'PUT', { pin })
    await this.refresh()
  }

  async removePin(userId: string) {
    await this.request(this.doorPath() + '/pins/' + encodeURIComponent(userId), 'DELETE')
    await this.refresh()
  }
  async saveTemporary(userId: string, start: string, end: string) {
    await this.request(this.doorPath() + '/temporary-access', 'POST', { userId, start, end })
    await this.refresh()
  }

  async revokeTemporary(id: string) {
    await this.request('/temporary-access/' + encodeURIComponent(id), 'DELETE')
    await this.refresh()
  }

  async resolveAlert(id: string) {
    await this.request('/alerts/' + encodeURIComponent(id) + '/resolve', 'POST')
    await this.refresh()
  }

  async setSecurity(mode: Mode, dual: boolean) {
    await this.request(this.doorPath() + '/security', 'PUT', { mode, dual })
    await this.refresh()
  }
}
