import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight, Bell, CalendarDays, CircleHelp, DoorClosed, DoorOpen, Eye, Fingerprint, Hash, History, KeyRound,
  LockKeyhole, MapPin, Settings, Shield, Timer, UnlockKeyhole, Users, Wifi, WifiOff,
} from 'lucide-react'
import { Badge, CommandFeedback, Empty, Heading, Modal, Notice, reasonText } from '../components/ui'
import type { AccessService, Event, Snapshot } from '../types/access'
import { calendar, clock, dateKey } from '../services/time'

const shortcuts = [
  ['/fingerprints', 'Vân tay', Fingerprint], ['/pins', 'Mã PIN', Hash], ['/users', 'Người dùng', Users],
  ['/permissions', 'Phân quyền', KeyRound], ['/schedules', 'Lịch truy cập', CalendarDays],
  ['/temporary-access', 'Quyền tạm thời', Timer], ['/logs', 'Nhật ký', History],
  ['/alerts', 'Cảnh báo', Bell], ['/ai', 'Giám sát AI', Eye], ['/security', 'Bảo mật', Shield], ['/settings', 'Cài đặt', Settings],
] as const

export function EventList({ events, detail = false }: { events: Event[]; detail?: boolean }) {
  return events.length ? <ul className="records">{events.map(event => <li key={event.id}>
    <span className={'record-icon ' + event.result.toLowerCase()}>{event.authMethod === 'PIN' ? <Hash size={19} aria-hidden /> : <Fingerprint size={19} aria-hidden />}</span>
    <span className="record-main"><strong>{event.actor}</strong><small>{reasonText[event.reason] ?? event.reason}</small>{detail && <small>{event.doorId}{event.authMethod === 'PIN' && ' · Mã PIN'} · {event.reason}{event.source === 'OFFLINE' && ' · Quyết định tại thiết bị'}</small>}</span>
    <span className="record-end"><Badge tone={event.result === 'GRANTED' ? 'good' : event.result === 'DENIED' || event.result === 'ERROR' ? 'bad' : 'warn'}>{({ GRANTED: 'Cho phép', DENIED: 'Từ chối', PENDING: 'Đang chờ', ERROR: 'Lỗi' })[event.result]}</Badge>
      <time dateTime={event.at} title={calendar.format(new Date(event.at))}>{detail && calendar.format(new Date(event.at)) + ' · '}{clock.format(new Date(event.at))}</time></span>
  </li>)}</ul> : <Empty>Không có sự kiện phù hợp.</Empty>
}

export function Dashboard({ data, service, now, detail = false, live = false, stale = false }: { data: Snapshot; service: AccessService; now: number; detail?: boolean; live?: boolean; stale?: boolean }) {
  const [confirm, setConfirm] = useState<'unlock' | 'lock' | null>(null)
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
  const busy = command?.status === 'PENDING' || data.enrollment?.status === 'PENDING'
  const canUnlock = online && door.mode === 'NORMAL' && !door.dual && !cooldown && !busy
    && locked && (!live || (door.actuatorOk === true && Boolean(door.policyVersion)))
  const canLock = Boolean(service.lock && online && closed && door.actuator === 'UNLOCKED'
    && door.sensorOk && door.actuatorOk && door.policyVersion && !busy)
  const today = data.events.filter(event => dateKey.format(new Date(event.at)) === dateKey.format(now))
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
            <button className="lock-ring" disabled={!canUnlock || sending} aria-label={live ? 'Mở khóa từ xa' : 'Yêu cầu mở khóa mô phỏng'} onClick={() => { setActionError(''); setConfirm('unlock') }}>
              <span><LockIcon size={48} strokeWidth={1.7} aria-hidden /></span>
            </button>
            <strong>{!door.actuator ? 'Chưa có trạng thái chốt' : !online ? 'Trạng thái cũ của chốt' : locked ? 'Chốt đang khóa' : 'Chốt đã mở khóa'}</strong>
            <p>{!online ? 'Cần kết nối thiết bị để gửi lệnh' : busy ? 'Chờ thiết bị phản hồi' : cooldown ? 'Thiết bị đang trong thời gian chờ bảo mật' : door.mode !== 'NORMAL' || door.dual ? 'Chính sách hiện tại chặn mở từ xa' : live && !door.policyVersion ? 'Chờ thiết bị xác nhận chính sách' : live && door.actuatorOk !== true ? 'Thiết bị báo lỗi chốt' : locked ? 'Chạm để yêu cầu mở khóa' : !closed && door.firmware?.startsWith('wokwi-esp32/') ? 'Chờ cửa đóng để tự khóa' : 'Chốt sẽ tự khóa lại'}</p>
            {canLock && <button className="secondary" disabled={sending} onClick={() => { setActionError(''); setConfirm('lock') }}>Khóa từ xa</button>}
          </div>
          <div className="lock-meta"><span>{door.deviceId}{door.virtual && (door.firmware?.startsWith('wokwi-esp32/') ? ' · Wokwi ESP32' : ' · Python Simulator')}</span><span>{door.lastSeen ? 'Heartbeat gần nhất · ' + clock.format(new Date(door.lastSeen)) + ' ICT' : 'Chưa nhận heartbeat'}</span></div>
        </section>
        <CommandFeedback command={command} simulated={simulated} />
        {!online && door.lastSeen && <Notice>Dữ liệu cũ từ lần kết nối gần nhất.</Notice>}
        {approval && <Notice>Chờ người thứ hai xác nhận · {Math.max(0, Math.ceil((approval.expiry - now) / 1000))} giây</Notice>}
        <div className="status-grid">
          <div className="panel status-tile"><span className="tile-icon"><DoorIcon size={20} aria-hidden /></span><div><small>Cảm biến cửa</small><strong>{!door.position ? 'Chưa có dữ liệu' : closed ? 'Đã đóng' : 'Đang mở'}</strong>{!online && door.lastSeen && <small>Dữ liệu cũ</small>}</div></div>
          <div className="panel status-tile"><span className="tile-icon"><LockIcon size={20} aria-hidden /></span><div><small>Trạng thái chốt</small><strong>{!door.actuator ? 'Chưa có dữ liệu' : locked ? 'Đã khóa' : 'Đã mở khóa'}</strong>{!online && door.lastSeen && <small>Dữ liệu cũ</small>}</div></div>
          <Link to="/security" className="panel status-tile"><span className="tile-icon"><Shield size={20} aria-hidden /></span><div><small>Bảo mật</small><strong>{door.mode ? ({ NORMAL: 'Bình thường', ELEVATED: 'Tăng cường', LOCKDOWN: 'Phong tỏa' })[door.mode] : 'Chưa áp dụng'}</strong></div></Link>
        </div>
        <section className="panel shortcuts"><h2>Quản lý truy cập</h2><div className="shortcut-grid">{shortcuts.map(([to, label, Icon]) => <Link key={to} to={to}><span className="tile-icon"><Icon size={21} aria-hidden /></span>{label}</Link>)}</div></section>
      </div>
      <div className="dashboard-flow">
        <section className="panel summary"><div className="section-head"><h2>Truy cập hôm nay</h2><span>{calendar.format(now)}</span></div>
          <div className="metrics"><div><strong>{counts.total}</strong><small>Tổng lượt</small></div><div><strong>{counts.granted}</strong><small>Cho phép</small></div><div><strong>{counts.denied}</strong><small>Từ chối</small></div></div>
        </section>
        <section className="panel"><div className="section-head"><h2>Hoạt động gần đây</h2><Link to="/logs" className="text-link">Tất cả <ArrowRight size={15} aria-hidden /></Link></div><EventList events={data.events.slice(0, 4)} /></section>
        <section className="panel"><div className="section-head"><h2>Cảnh báo cần xử lý</h2><Badge tone={alerts.length ? 'warn' : 'good'}>{alerts.length}</Badge></div>
          {alerts.length ? <ul className="records">{alerts.slice(0, 3).map(alert => <li key={alert.id}><span className="record-icon amber"><Bell size={18} aria-hidden /></span><span className="record-main"><strong>{alert.title}</strong><small>{door.name} · {clock.format(new Date(alert.at))} ICT</small></span><Link className="text-link" to="/alerts">Xem <span className="sr-only">{alert.title}</span><ArrowRight size={15} aria-hidden /></Link></li>)}</ul> : <Empty>Không có cảnh báo đang mở.</Empty>}
        </section>
      </div>
    </div>
    {confirm && <Modal title={confirm === 'lock' ? 'Xác nhận khóa' : 'Xác nhận mở khóa'} onClose={() => { if (!sending) setConfirm(null) }}>
      <p>{confirm === 'lock' ? 'Gửi lệnh khóa tới ' : 'Gửi lệnh mở khóa tới '}{door.name}. Kết quả xuất hiện sau khi thiết bị phản hồi.</p>
      {actionError && <p className="form-error" role="alert">{actionError}</p>}
      <div className="dialog-actions"><button className="secondary" disabled={sending} onClick={() => setConfirm(null)}>Hủy</button>
        <button className="primary" disabled={!(confirm === 'lock' ? canLock : canUnlock) || sending} onClick={async () => {
          setSending(true)
          try {
            if (confirm === 'lock') await service.lock?.()
            else await service.unlock()
            setConfirm(null)
          } catch (error) {
            setActionError(error instanceof Error ? error.message : 'Không gửi được lệnh.')
          } finally {
            setSending(false)
          }
        }}>{sending ? 'Đang gửi…' : confirm === 'lock' ? 'Gửi lệnh khóa' : simulated ? 'Gửi lệnh mô phỏng' : 'Gửi lệnh mở khóa'}</button>
      </div>
    </Modal>}
  </>
}
