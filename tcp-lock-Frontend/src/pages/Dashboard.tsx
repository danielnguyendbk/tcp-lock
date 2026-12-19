import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight, Bell, CircleHelp, DoorClosed, DoorOpen, Fingerprint, History, KeyRound,
  LockKeyhole, MapPin, Settings, Shield, UnlockKeyhole, Users, Wifi, WifiOff,
} from 'lucide-react'
import { Badge, CommandFeedback, Empty, Heading, Modal, Notice, reasonText } from '../components/ui'
import type { AccessService, Event, Snapshot } from '../types/access'
import { calendar, clock, dateKey } from '../services/time'

const shortcuts = [
  ['/fingerprints', 'Vân tay', Fingerprint], ['/users', 'Người dùng', Users],
  ['/pins', 'Mã PIN', KeyRound], ['/logs', 'Nhật ký', History],
  ['/alerts', 'Cảnh báo', Bell], ['/security', 'Bảo mật', Shield], ['/settings', 'Cài đặt', Settings],
] as const

export function EventList({ events, detail = false }: { events: Event[]; detail?: boolean }) {
  return events.length ? <ul className="records">{events.map(event => <li key={event.id}>
    <span className={'record-icon ' + event.result.toLowerCase()}><Fingerprint size={19} aria-hidden /></span>
    <span className="record-main"><strong>{event.actor}</strong><small>{reasonText[event.reason] ?? event.reason}</small>{detail && <small>{event.doorId} · {event.reason}{event.method && ' · ' + event.method}{event.sequence != null && ' · #' + event.sequence}{event.approverIds?.length ? ' · ' + event.approverIds.join(' + ') : ''}{event.source === 'OFFLINE' && ' · Quyết định tại thiết bị'}</small>}</span>
    <span className="record-end"><Badge tone={event.result === 'GRANTED' ? 'good' : event.result === 'DENIED' || event.result === 'ERROR' ? 'bad' : 'warn'}>{({ GRANTED: 'Cho phép', DENIED: 'Từ chối', PENDING: 'Đang chờ', ERROR: 'Lỗi' })[event.result]}</Badge>
      {event.at ? <time dateTime={event.at} title={calendar.format(new Date(event.at))}>{detail && calendar.format(new Date(event.at)) + ' · '}{clock.format(new Date(event.at))}</time> : <small>Chưa rõ thời gian</small>}</span>
  </li>)}</ul> : <Empty>Không có sự kiện phù hợp.</Empty>
}

export function Dashboard({ data, service, now, detail = false, live = false, stale = false }: { data: Snapshot; service: AccessService; now: number; detail?: boolean; live?: boolean; stale?: boolean }) {
  const [confirm, setConfirm] = useState(false)
  const [sending, setSending] = useState(false)
  const [actionError, setActionError] = useState('')
  const { door, command, approval } = data
  const locked = door.actuator === 'LOCKED'
  const closed = door.position === 'CLOSED'
  const LockIcon = !door.actuator ? CircleHelp : locked ? LockKeyhole : UnlockKeyhole
  const DoorIcon = !door.position ? CircleHelp : closed ? DoorClosed : DoorOpen
  const online = door.online && !stale
  const cooldown = Boolean(door.cooldownUntil && now < Date.parse(door.cooldownUntil))
  const simulated = !live || Boolean(door.virtual)
  const busy = command?.status === 'PENDING' || data.enrollment?.status === 'PENDING' || data.enrollment?.status === 'ACCEPTED'
  const canUnlock = (!live || data.localFirst) && online && door.mode === 'NORMAL' && !door.dual && !cooldown && !busy
    && locked && (!live || (door.actuatorOk === true && Boolean(door.policyVersion) && data.operating?.applied !== false))
  const today = data.events.filter(event => event.at && dateKey.format(new Date(event.at)) === dateKey.format(now))
  const counts = data.today ?? { total: today.length, granted: today.filter(item => item.result === 'GRANTED').length, denied: today.filter(item => item.result === 'DENIED').length }
  const alerts = data.alerts.filter(alert => !alert.resolved)

  return <>
    <Heading title={detail ? 'Chi tiết cửa' : 'Tổng quan'} description={detail ? door.id : 'Theo dõi và quản lý truy cập tại Phòng Lab.'}
      action={<Link className="secondary" to={detail ? '/doors' : live ? '/devices' : '/simulator'}>{detail ? <DoorClosed size={17} aria-hidden /> : <Wifi size={17} aria-hidden />}{detail ? 'Danh sách cửa' : live ? 'Xem thiết bị' : 'Bộ mô phỏng'}</Link>} />
    <div className="dashboard-grid">
      <div className="dashboard-flow">
        <section className="lock-card" aria-labelledby="door-name">
          <div className="lock-top"><div><h2 id="door-name">{door.name}</h2><p><MapPin size={15} aria-hidden /> {door.location}</p></div>
            <span className={'connection ' + (online ? 'online' : 'offline')}>{online ? <Wifi size={15} aria-hidden /> : <WifiOff size={15} aria-hidden />}{online ? 'Trực tuyến' : stale && door.lastSeen ? 'Dữ liệu cũ' : door.lastSeen ? 'Ngoại tuyến' : 'Chưa nhận telemetry'}</span>
          </div>
          <div className="lock-control">
            <button className="lock-ring" disabled={!canUnlock || sending} aria-label={live ? 'Mở khóa từ xa' : 'Yêu cầu mở khóa mô phỏng'} onClick={() => { setActionError(''); setConfirm(true) }}>
              <span><LockIcon size={48} strokeWidth={1.7} aria-hidden /></span>
            </button>
            <strong>{!door.actuator ? 'Chưa có lệnh chốt' : !online ? 'Lệnh chốt cũ' : locked ? 'Đã ra lệnh khóa' : 'Đã ra lệnh mở chốt'}</strong>
            <p>{!online ? 'Cần kết nối thiết bị để gửi lệnh' : busy ? 'Chờ thiết bị phản hồi' : cooldown ? 'Thiết bị đang trong thời gian chờ bảo mật' : door.mode !== 'NORMAL' || door.dual ? 'Chính sách hiện tại chặn mở từ xa' : live && (!door.policyVersion || data.operating?.applied === false) ? 'Chờ thiết bị xác nhận chính sách' : live && door.actuatorOk !== true ? 'Thiết bị báo lỗi servo' : locked ? 'Chạm để yêu cầu mở khóa' : door.position === 'OPEN' ? 'Chờ cửa đóng, sau đó tự khóa sau 1,5 giây' : 'Tự khóa theo thời gian cấu hình nếu cửa chưa mở'}</p>
          </div>
          <div className="lock-meta"><span>{door.deviceId}{door.virtual && ' · Python Simulator'}</span><span>{door.lastSeen ? 'Heartbeat gần nhất · ' + clock.format(new Date(door.lastSeen)) + ' ICT' : 'Chưa nhận heartbeat'}</span></div>
        </section>
        <CommandFeedback command={command} simulated={simulated} />
        {!online && door.lastSeen && <Notice>Dữ liệu cũ từ lần kết nối gần nhất.</Notice>}
        {approval && <Notice>Chờ người thứ hai xác nhận · {Math.max(0, Math.ceil((approval.expiry - now) / 1000))} giây</Notice>}
        <div className="status-grid">
          <div className="panel status-tile"><span className="tile-icon"><DoorIcon size={20} aria-hidden /></span><div><small>Cảm biến cửa</small><strong>{!door.position ? 'Chưa có dữ liệu' : closed ? 'Đã đóng' : 'Đang mở'}</strong>{!online && door.lastSeen && <small>Dữ liệu cũ</small>}</div></div>
          <div className="panel status-tile"><span className="tile-icon"><LockIcon size={20} aria-hidden /></span><div><small>Lệnh servo</small><strong>{!door.actuator ? 'Chưa có dữ liệu' : locked ? 'Đã ra lệnh khóa' : 'Đã ra lệnh mở'}</strong>{!online && door.lastSeen && <small>Dữ liệu cũ</small>}</div></div>
          <Link to="/security" className="panel status-tile"><span className="tile-icon"><Shield size={20} aria-hidden /></span><div><small>Bảo mật</small><strong>{door.mode ? ({ NORMAL: 'Bình thường', ELEVATED: 'Tăng cường', LOCKDOWN: 'Phong tỏa' })[door.mode] : 'Chưa áp dụng'}</strong></div></Link>
        </div>
        <section className="panel shortcuts"><h2>Quản lý truy cập</h2><div className="shortcut-grid">{shortcuts.map(([to, label, Icon]) => <Link key={to} to={to}><span className="tile-icon"><Icon size={21} aria-hidden /></span>{label}</Link>)}</div></section>
      </div>
      <div className="dashboard-flow">
        <section className="panel summary"><div className="section-head"><h2>Truy cập hôm nay</h2><span>{calendar.format(now)}</span></div>
          {(!online || !!data.historyLoss || !!data.unsynced) && <Notice>Lịch sử chưa đầy đủ.{data.historyLoss ? ` Thiết bị đã ghi đè ${data.historyLoss} sự kiện.` : ''}</Notice>}
          <div className="metrics"><div><strong>{counts.total}</strong><small>Tổng lượt</small></div><div><strong>{counts.granted}</strong><small>Cho phép</small></div><div><strong>{counts.denied}</strong><small>Từ chối</small></div></div>
        </section>
        <section className="panel"><div className="section-head"><h2>Hoạt động gần đây</h2><Link to="/logs" className="text-link">Tất cả <ArrowRight size={15} aria-hidden /></Link></div><EventList events={data.events.slice(0, 4)} /></section>
        <section className="panel"><div className="section-head"><h2>Cảnh báo cần xử lý</h2><Badge tone={alerts.length ? 'warn' : 'good'}>{alerts.length}</Badge></div>
          {alerts.length ? <ul className="records">{alerts.slice(0, 3).map(alert => <li key={alert.id}><span className="record-icon amber"><Bell size={18} aria-hidden /></span><span className="record-main"><strong>{reasonText[alert.reason] ?? alert.title}</strong><small>{door.name} · {alert.at ? clock.format(new Date(alert.at)) + ' ICT' : 'Chưa rõ thời gian'}</small></span><Link className="text-link" to="/alerts">Xem <span className="sr-only">{alert.title}</span><ArrowRight size={15} aria-hidden /></Link></li>)}</ul> : <Empty>Không có cảnh báo đang mở.</Empty>}
        </section>
      </div>
    </div>
    {confirm && <Modal title="Xác nhận mở khóa" onClose={() => { if (!sending) setConfirm(false) }}>
      <p>{simulated ? 'Gửi lệnh tới khóa mô phỏng ' : 'Gửi lệnh mở khóa tới '}{door.name}. Kết quả xuất hiện sau khi thiết bị phản hồi.</p>
      {actionError && <p className="form-error" role="alert">{actionError}</p>}
      <div className="dialog-actions"><button className="secondary" disabled={sending} onClick={() => setConfirm(false)}>Hủy</button>
        <button className="primary" disabled={!canUnlock || sending} onClick={async () => {
          setSending(true)
          try {
            await service.unlock()
            setConfirm(false)
          } catch (error) {
            setActionError(error instanceof Error ? error.message : 'Không gửi được lệnh.')
          } finally {
            setSending(false)
          }
        }}>{sending ? 'Đang gửi…' : simulated ? 'Gửi lệnh mô phỏng' : 'Gửi lệnh mở khóa'}</button>
      </div>
    </Modal>}
  </>
}
