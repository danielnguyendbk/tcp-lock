import { OperatingAudit, OperatingForm } from '../components/OperatingForm'
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ChevronRight, Fingerprint, Plus, Wifi } from 'lucide-react'
import { Badge, CommandFeedback, Empty, Form, Heading, Modal, Notice, reasonText } from '../components/ui'
import { EventList } from './Dashboard'
import type { MockAccess } from '../mocks/access'
import type { AccessService, Evidence, Mode, Outcome, Person, Snapshot } from '../types/access'
import { calendar, clock } from '../services/time'

const field = (data: FormData, key: string) => String(data.get(key) ?? '')
const stamp = (value: string | null) => !value ? 'Chưa rõ thời gian' : calendar.format(new Date(value)) + ' · ' + clock.format(new Date(value)) + ' ICT'

function List({ children, empty }: { children: ReactNode[]; empty: string }) {
  return children.length ? <ul className="records module-records">{children}</ul> : <Empty>{empty}</Empty>
}

function Row({ title, meta, children }: { title: string; meta?: string; children?: ReactNode }) {
  return <li><span className="record-main"><strong>{title}</strong>{meta && <small>{meta}</small>}</span>{children}</li>
}

function EvidenceList({ evidence }: { evidence?: Evidence[] }) {
  if (!evidence?.length) return null
  return <details className="risk-evidence"><summary>Sự kiện nguồn ({evidence.length})</summary><ul>{evidence.map(item => <li key={item.eventId}>
    <strong>{reasonText[item.reason] ?? item.reason} · +{item.weight}</strong><small>{stamp(item.at)} · {item.eventId}</small>
  </li>)}</ul></details>
}

function UserSelect({ people, label = 'Người dùng', defaults, required = true }: {
  people: Person[]; label?: string; defaults?: string; required?: boolean
}) {
  return <label>{label}<select name="user" required={required} defaultValue={defaults ?? ''}>
    <option value="" disabled={required}>{required ? 'Chọn người dùng' : 'Tất cả người dùng'}</option>
    {people.map(person => <option key={person.id} value={person.id}>{person.name}</option>)}
  </select></label>
}

interface ModuleProps {
  page: string
  data: Snapshot
  service: AccessService
  simulator: MockAccess | null
  now: number
  browserOnline: boolean
}

export function Modules({ page, data, service, simulator, now, browserOnline }: ModuleProps) {
  const [editing, setEditing] = useState<Person>()
  const [formOpen, setFormOpen] = useState(false)
  const [removingFingerprint, setRemovingFingerprint] = useState<number>()
  const [pinType, setPinType] = useState<'ADMIN' | 'UNLOCK'>('UNLOCK')
  const [mutationError, setMutationError] = useState('')
  const [deleting, setDeleting] = useState(false)
  const [lockdown, setLockdown] = useState<{ mode: Mode; dual: boolean }>()
  const [requestState, setRequestState] = useState<'ready' | 'loading' | 'error'>('ready')
  const { door, people } = data
  const name = (id: string | null) => people.find(person => person.id === id)?.name ?? id ?? 'Chưa gán tên'
  const pendingEnroll = data.enrollment?.status === 'PENDING' || data.enrollment?.status === 'ACCEPTED'
  const pendingDelete = data.deletion?.status === 'PENDING' || data.deletion?.status === 'ACCEPTED'
  const fingerprintBusy = pendingEnroll || pendingDelete || data.command?.status === 'PENDING' ||
    data.change?.status === 'PENDING' || data.change?.status === 'ACCEPTED'
  const deviceOnline = door.online && browserOnline && !data.stale && Boolean(simulator || data.localFirst && door.policyVersion)
  async function runAction(update: () => void | Promise<void>) {
    setDeleting(true)
    setMutationError('')
    try {
      await update()
    } catch (error) {
      setMutationError(error instanceof Error ? error.message : 'Không thể cập nhật dữ liệu.')
    } finally {
      setDeleting(false)
    }
  }

  const refreshAction = service.refresh && <button className="secondary" disabled={deleting || !deviceOnline} onClick={() => { void runAction(() => service.refresh!()) }}>Làm mới</button>
  const mutationFeedback = mutationError && <p className="padded form-error" role="alert">{mutationError}</p>
  const personForm = formOpen && <Modal title={editing ? 'Sửa người dùng' : 'Thêm người dùng'} onClose={() => setFormOpen(false)}>
    {editing && <p>Vân tay: {data.fingerprints.filter(fp => fp.userId === editing.id).map(fp => 'ID ' + fp.slot).join(', ') || 'Chưa liên kết'}</p>}
    <Form disabled={!deviceOnline || fingerprintBusy} submit={async values => {
      await service.savePerson({ id: editing?.id ?? crypto.randomUUID(), name: field(values, 'name'), active: values.has('active') })
      setFormOpen(false)
    }}><label>Họ tên<input name="name" required maxLength={100} defaultValue={editing?.name} /></label>
      <label className="check"><input name="active" type="checkbox" defaultChecked={editing?.active ?? true} /> Đang hoạt động</label>
    </Form>
  </Modal>

  switch (page) {
    case 'settings':
      return <><Heading title="Cài đặt cửa" description={simulator ? 'Cấu hình dữ liệu mô phỏng trong trình duyệt.' : 'Điều chỉnh vận hành và theo dõi thiết bị xác nhận.'} /><OperatingForm data={data} service={service} online={deviceOnline} /></>
    case 'devices':
      return <><Heading title="Thiết bị" description={simulator ? 'Kết nối, heartbeat và trạng thái thiết bị mẫu.' : 'Thiết bị đã đăng ký và heartbeat gần nhất.'} action={simulator && <Link className="secondary" to="/simulator">Bộ mô phỏng</Link>} />
        <div className="panel"><div className="section-head"><h2>Thiết bị đã đăng ký</h2><button className="secondary" disabled={requestState === 'loading'} onClick={async () => {
          setRequestState('loading')
          try {
            if (!navigator.onLine) throw new Error('Offline')
            if (simulator) {
              await new Promise(resolve => window.setTimeout(resolve, 400))
              simulator.heartbeat()
            } else await service.refresh?.()
            setRequestState('ready')
          } catch {
            setRequestState('error')
          }
        }}>Làm mới</button></div>
          {requestState === 'loading' ? <p className="empty" role="status">Đang tải thiết bị…</p> : requestState === 'error' ? <p className="empty" role="alert">Không tải được thiết bị. Kiểm tra kết nối và thử lại.</p> :
            <Link className="door-link" to={'/doors/' + door.id}><span className="tile-icon"><Wifi size={22} aria-hidden /></span>
              <span><strong>{door.deviceId} · {door.name}</strong><small>{door.lastSeen ? 'Heartbeat · ' + stamp(door.lastSeen) : 'Chưa nhận heartbeat'}</small>{door.firmware && <small>{door.firmware} · Cảm biến {door.sensorOk ? 'OK' : 'lỗi'} · Chốt {door.actuatorOk ? 'OK' : 'lỗi'}</small>}</span>
              <Badge tone={deviceOnline ? 'good' : 'warn'}>{deviceOnline ? 'Trực tuyến' : door.lastSeen ? 'Dữ liệu cũ' : 'Chờ telemetry'}</Badge><ChevronRight size={18} aria-hidden />
            </Link>}
        </div>
      </>
    case 'pins':
      return <><Heading title="Mã PIN" description={door.name} /><section className="panel padded">
        <p>PIN mở cửa dùng chung. PIN quản trị bảo vệ menu tại khóa.</p>
        {location.protocol !== 'https:' && service.changePin && <Notice>Cần mở trang qua HTTPS để gửi PIN.</Notice>}
        {!service.changePin && <Notice>Đổi PIN qua web cần kết nối API với thiết bị hỗ trợ.</Notice>}
        <Form disabled={!deviceOnline || !service.changePin || location.protocol !== 'https:'} label="Gửi yêu cầu đổi PIN" submit={async values => {
          const pin = field(values, 'newPin')
          if (pin !== field(values, 'repeat')) throw new Error('Hai lần nhập PIN mới chưa khớp.')
          await service.changePin!(pinType, pin, field(values, 'current'), field(values, 'password'))
        }}>
          <label>Loại PIN<select value={pinType} onChange={e => setPinType(e.target.value as typeof pinType)}><option value="UNLOCK">PIN mở cửa</option><option value="ADMIN">PIN quản trị</option></select></label>
          <label>Mật khẩu tài khoản web<input type="password" name="password" autoComplete="current-password" required /></label>
          {pinType === 'ADMIN' && <label>PIN quản trị hiện tại<input type="password" name="current" inputMode="numeric" pattern="[0-9]{6,8}" required /></label>}
          <label>PIN mới (6–8 chữ số)<input type="password" name="newPin" inputMode="numeric" pattern="[0-9]{6,8}" autoComplete="new-password" required /></label>
          <label>Nhập lại PIN mới<input type="password" name="repeat" inputMode="numeric" pattern="[0-9]{6,8}" autoComplete="new-password" required /></label>
        </Form></section></>
    case 'users':
      return <><Heading title="Người dùng" description="Quản lý hồ sơ và quyền sử dụng tài khoản truy cập." action={
        <button className="primary" disabled={!deviceOnline} onClick={() => { setEditing(undefined); setFormOpen(true) }}><Plus size={18} aria-hidden /> Thêm người dùng</button>} />
        <div className="panel"><List empty="Chưa có người dùng.">{people.map(person => <Row key={person.id} title={person.name} meta={[person.code, data.fingerprints.filter(fp => fp.userId === person.id).map(fp => 'ID ' + fp.slot).join(', ')].filter(Boolean).join(' · ')}>
          <Badge tone={person.active ? 'good' : 'neutral'}>{person.active ? 'Hoạt động' : 'Vô hiệu hóa'}</Badge>
          <button className="secondary" disabled={!deviceOnline} aria-label={'Sửa ' + person.name} onClick={() => { setEditing(person); setFormOpen(true) }}>Sửa</button>
        </Row>)}</List></div>
        {personForm}
      </>
    case 'fingerprints':
      return <><Heading title="Vân tay" description={door.name + ' · ' + door.deviceId} />
        <div className="module-grid">
          <section className="panel"><div className="section-head"><h2>Vân tay đã liên kết</h2><Fingerprint size={20} aria-hidden /></div>
            <List empty="Chưa liên kết vân tay.">{data.fingerprints.map(fp => <Row key={fp.deviceId + fp.slot} title={name(fp.userId)} meta={'ID ' + fp.slot + ' · ' + fp.deviceId}>
              <button className="secondary" disabled={!deviceOnline || fingerprintBusy || !people.some(person => person.id === fp.userId)} aria-label={'Gán tên ID ' + fp.slot} onClick={() => { setEditing(people.find(person => person.id === fp.userId)); setFormOpen(true) }}>Gán tên</button>
              {service.deleteFingerprint && <button className="secondary" disabled={!deviceOnline || fingerprintBusy} onClick={() => setRemovingFingerprint(fp.slot)}>Xóa ID {fp.slot}</button>}
            </Row>)}</List>
            <CommandFeedback command={data.deletion} deletion simulated={Boolean(simulator || door.virtual)} />
          </section>
          <section className="panel padded"><h2>Đăng ký vân tay</h2><p>Chọn người dùng và nhập ID muốn đăng ký, rồi đặt ngón tay theo hướng dẫn tại khóa. ID đã có mẫu sẽ bị từ chối.</p>
            <Form label="Bắt đầu đăng ký" disabled={!deviceOnline || fingerprintBusy} submit={async values => {
              await service.enroll(field(values, 'user'), Number(values.get('slot')))
            }}>
              <UserSelect people={people.filter(person => person.active)} />
              <label>ID vân tay<input type="number" name="slot" min="1" max="65535" step="1" required /></label>
            </Form>
            {!deviceOnline && <Notice>Đăng ký từ web cần kết nối thiết bị.</Notice>}
            <CommandFeedback command={data.enrollment} enrollment simulated={Boolean(simulator || door.virtual)} />
          </section>
        </div>
        {personForm}
        {removingFingerprint !== undefined && service.deleteFingerprint && <Modal title={'Xóa vân tay ID ' + removingFingerprint} onClose={() => setRemovingFingerprint(undefined)}>
          <p>Khóa vô hiệu liên kết trước khi xóa mẫu và xác nhận kết quả.</p>
          <Form disabled={!deviceOnline || fingerprintBusy} label="Gửi yêu cầu xóa" submit={async () => {
            await service.deleteFingerprint!(removingFingerprint)
            setRemovingFingerprint(undefined)
          }}>{null}</Form>
        </Modal>}
      </>
    case 'alerts':
      return <><Heading title="Cảnh báo" description={simulator ? 'Theo dõi và xử lý sự kiện của thiết bị mẫu.' : 'Theo dõi cảnh báo từ luật truy cập và báo cáo cảm biến.'} action={refreshAction} />{mutationFeedback}<section className="panel"><List empty="Chưa có cảnh báo.">{data.alerts.map(alert =>
        <Row key={alert.id} title={reasonText[alert.reason] ?? alert.title} meta={alert.reason + ' · ' + stamp(alert.at)}>
          <Badge tone={alert.resolved ? 'good' : 'warn'}>{alert.resolved ? 'Đã xử lý' : 'Đang mở'}</Badge>
          <EvidenceList evidence={alert.evidence} />
          {!alert.resolved && (alert.reason === 'DOOR_LEFT_OPEN' ? <small>Chờ cảm biến báo cửa đóng</small> : <button className="secondary" disabled={deleting || !deviceOnline} onClick={() => { void runAction(() => service.resolveAlert(alert.id)) }}>Xác nhận xử lý</button>)}
        </Row>,
      )}</List></section></>
    case 'security':
      return <><Heading title="Bảo mật" description={'Chính sách hiện tại của ' + door.name + '.'} action={refreshAction} />{mutationFeedback}<div className="module-grid">
        <section className="panel padded"><h2>Chế độ đang áp dụng</h2><Badge tone={door.mode === 'LOCKDOWN' ? 'bad' : door.mode === 'ELEVATED' ? 'warn' : 'good'}>{door.mode}</Badge>
          <p>{door.mode === 'LOCKDOWN' ? 'Đang chặn các yêu cầu truy cập.' : door.dual || door.mode === 'ELEVATED' ? 'Yêu cầu hai người xác nhận.' : 'Khóa xác thực tại cửa.'}</p>
          {door.cooldownUntil && Date.parse(door.cooldownUntil) > now && <Notice>Tạm chặn quét · Còn {Math.ceil((Date.parse(door.cooldownUntil) - now) / 1000)} giây</Notice>}
          {data.approval && <Notice>{name(data.approval.userId)} đã xác nhận · Còn {Math.max(0, Math.ceil((data.approval.expiry - now) / 1000))} giây</Notice>}
          <Link className="text-link" to="/alerts">Xem cảnh báo <ChevronRight size={16} aria-hidden /></Link>
          <div className="security-inspection">
            <h2>Rủi ro và chính sách ngoại tuyến</h2>
            {data.risk ? <><p>Đánh giá gần nhất · {stamp(data.risk.at)}</p><p><Badge tone={data.risk.level === 'HIGH' ? 'bad' : data.risk.level === 'MEDIUM' ? 'warn' : 'neutral'}>{data.risk.level} · {data.risk.score} điểm</Badge></p><EvidenceList evidence={data.risk.evidence} /></> : <p>Chưa có đánh giá rủi ro.</p>}
            <p>{door.policyVersion ? 'Thiết bị đã xác nhận phiên bản chính sách ' + door.policyVersion : 'Chờ thiết bị xác nhận chính sách ngoại tuyến.'}</p>
            <Link className="text-link" to="/logs">Xem sự kiện truy cập <ChevronRight size={16} aria-hidden /></Link>
          </div>
        </section>
        <section className="panel padded"><h2>Cập nhật chính sách</h2><Form key={door.mode + String(door.dual)} disabled={deleting || !deviceOnline} submit={async values => {
          const next = { mode: field(values, 'mode') as Mode, dual: values.has('dual') }
          if (next.mode === 'LOCKDOWN' && door.mode !== 'LOCKDOWN') setLockdown(next)
          else await service.setSecurity(next.mode, next.dual)
        }}><label>Chế độ<select name="mode" defaultValue={door.mode ?? 'NORMAL'}><option value="NORMAL">Bình thường</option><option value="ELEVATED">Tăng cường</option><option value="LOCKDOWN">Phong tỏa</option></select></label>
          <label className="check"><input name="dual" type="checkbox" defaultChecked={door.dual} /> Yêu cầu hai người xác nhận</label>
        </Form></section></div>
        <OperatingForm data={data} service={service} online={deviceOnline} />
        {lockdown && <Modal title="Xác nhận phong tỏa" onClose={() => setLockdown(undefined)}>
          <p>{simulator ? 'Chế độ này chặn truy cập và mở khóa từ xa trong phiên mô phỏng.' : 'Chế độ này chặn các yêu cầu truy cập tại cửa cho đến khi quản trị viên đổi chính sách.'}</p>{mutationFeedback}<div className="dialog-actions">
            <button className="secondary" onClick={() => setLockdown(undefined)}>Hủy</button><button className="danger" disabled={deleting || !deviceOnline} onClick={() => { void runAction(async () => { await service.setSecurity(lockdown.mode, lockdown.dual); setLockdown(undefined) }) }}>Bật phong tỏa</button>
          </div>
        </Modal>}
      </>
    case 'audit':
      return <><Heading title="Nhật ký kiểm toán" description="Lịch sử thao tác quản trị." /><div className="panel"><List empty="Chưa có thao tác quản trị.">{data.audit.map(item => <Row key={item.id} title={item.action} meta={[item.target, item.actor, stamp(item.at)].filter(Boolean).join(' · ')}><OperatingAudit details={item.details} /></Row>)}</List></div></>
    case 'simulator':
      if (!simulator) return null
      return <><Heading title="Bộ mô phỏng" description="Điều khiển dữ liệu thiết bị mẫu trong phiên trình duyệt." />
        <div className="module-grid"><section className="panel padded"><h2>Kết nối và cảm biến</h2>
          <div className="control-row"><Badge tone={door.online ? 'good' : 'warn'}>{door.online ? 'Trực tuyến' : 'Ngoại tuyến'}</Badge><button className="secondary" disabled={!browserOnline} onClick={() => simulator.setOnline(!door.online)}>{door.online ? 'Ngắt thiết bị' : 'Kết nối thiết bị'}</button></div>
          <div className="control-row"><Badge>{door.position === 'OPEN' ? 'Cửa đang mở' : 'Cửa đã đóng'}</Badge><button className="secondary" disabled={!door.online} onClick={() => simulator.setPosition(door.position === 'OPEN' ? 'CLOSED' : 'OPEN')}>{door.position === 'OPEN' ? 'Đóng cửa mẫu' : 'Mở cửa mẫu'}</button></div>
          {!door.online && <Notice>Dữ liệu cũ · Các thao tác cảm biến đang tạm dừng.</Notice>}
          <Form label="Quét vân tay mẫu" disabled={!door.online} submit={values => simulator.scan(Number(field(values, 'slot')))}>
            <label>Vân tay<select name="slot">{data.fingerprints.map(fp => <option key={fp.slot} value={fp.slot}>{'ID ' + fp.slot + ' · ' + name(fp.userId)}</option>)}<option value="0">Vân tay lạ</option></select></label>
          </Form>
          {data.approval && <Notice>Chờ người thứ hai xác nhận · {Math.max(0, Math.ceil((data.approval.expiry - now) / 1000))} giây</Notice>}
        </section><section className="panel padded"><h2>Phản hồi cho yêu cầu tiếp theo</h2>
          <div className="form">{(['command', 'enrollment'] as const).map(kind => <label key={kind}>{kind === 'command' ? 'Kết quả lệnh mở khóa' : 'Kết quả đăng ký vân tay'}<select defaultValue={simulator.getOutcome(kind)} onChange={event => simulator.setOutcome(kind, event.target.value as Outcome)}>
            <option value="success">Xác nhận thực thi</option><option value="failure">Báo lỗi thiết bị</option><option value="timeout">Không phản hồi</option>
          </select></label>)}</div>
          <Link to="/" className="text-link">Về tổng quan <ChevronRight size={16} aria-hidden /></Link>
        </section></div>
        <section className="panel spaced"><div className="section-head"><h2>Kết quả quét gần đây</h2></div><EventList events={data.events.slice(0, 4)} /></section>
      </>
  }
}
