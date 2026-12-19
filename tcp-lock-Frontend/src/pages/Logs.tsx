import { useEffect, useState } from 'react'
import { Empty, Heading } from '../components/ui'
import type { AccessService, Event, LogFilters, Snapshot } from '../types/access'
import { dateKey } from '../services/time'
import { EventList } from './Dashboard'

const initial: LogFilters = { user: '', result: '', date: '', door: '' }

export function Logs({ data, service }: { data: Snapshot; service: AccessService }) {
  const [filters, setFilters] = useState(initial)
  const [offset, setOffset] = useState(0)
  const [retry, setRetry] = useState(0)
  const [remote, setRemote] = useState<{ events: Event[]; error?: string; key: string }>()
  const key = JSON.stringify([filters, offset, retry, data.events[0]?.id])
  const listEvents = service.listEvents
  useEffect(() => {
    if (!listEvents) return
    const controller = new AbortController()
    const timer = window.setTimeout(async () => {
      try {
        const events = await listEvents(filters, offset, controller.signal)
        if (!controller.signal.aborted) setRemote({ events, key })
      } catch (error) {
        if (!controller.signal.aborted) setRemote({ events: [], key, error: error instanceof Error ? error.message : 'Không tải được nhật ký.' })
      }
    }, 180)
    return () => { window.clearTimeout(timer); controller.abort() }
  }, [filters, offset, key, listEvents])

  function update(name: keyof LogFilters, value: string) {
    setOffset(0)
    setFilters(previous => ({ ...previous, [name]: value }))
  }

  const events = listEvents ? remote?.events ?? [] : data.events.filter(event =>
    (!filters.user || event.actor.toLocaleLowerCase('vi').includes(filters.user.trim().toLocaleLowerCase('vi'))) &&
    (!filters.result || event.result === filters.result) &&
    (!filters.date || event.at && dateKey.format(new Date(event.at)) === filters.date) &&
    (!filters.door || event.doorId === filters.door),
  )

  return <><Heading title="Nhật ký truy cập" description={listEvents ? 'Lịch sử lưu trong PostgreSQL · giờ Việt Nam.' : 'Lịch sử xác thực của thiết bị mô phỏng (giờ Việt Nam).'} />
    <section className="panel"><div className="filters">
      <label>Người thực hiện<input type="search" maxLength={100} placeholder="Tìm theo tên" value={filters.user} onChange={e => update('user', e.target.value)} /></label>
      <label>Kết quả<select value={filters.result} onChange={e => update('result', e.target.value)}><option value="">Tất cả</option><option value="GRANTED">Cho phép</option><option value="DENIED">Từ chối</option><option value="PENDING">Đang chờ</option>{listEvents && <option value="ERROR">Lỗi</option>}</select></label>
      <label>Ngày<input type="date" value={filters.date} onChange={e => update('date', e.target.value)} /></label>
      <label>Cửa<select value={filters.door} onChange={e => update('door', e.target.value)}><option value="">Tất cả</option><option value={data.door.id}>{data.door.name}</option></select></label>
    </div>
    {listEvents && remote?.key !== key ? <p className="empty" role="status">Đang tải nhật ký…</p> :
      listEvents && remote?.error ? <div className="padded"><p role="alert">{remote.error}</p><button className="secondary" onClick={() => setRetry(retry + 1)}>Thử lại</button></div> :
      events.length ? <EventList events={events} detail /> : <Empty>Không có sự kiện phù hợp.</Empty>}
    {listEvents && remote?.key === key && !remote.error && (offset > 0 || events.length === 50) && <div className="padded dialog-actions">
      <button className="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 50))}>Trang trước</button>
      <button className="secondary" disabled={events.length < 50} onClick={() => setOffset(offset + 50)}>Trang sau</button>
    </div>}
    </section>
  </>
}
