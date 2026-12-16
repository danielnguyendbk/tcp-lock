import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ChevronRight, Fingerprint, Hash, Plus, Wifi } from 'lucide-react'
import { Badge, CommandFeedback, Empty, Form, Heading, Modal, Notice, reasonText } from '../components/ui'
import { EventList } from './Dashboard'
import type { MockAccess } from '../mocks/access'
import type { AccessService, Evidence, Mode, Outcome, Person, Snapshot } from '../types/access'
import { calendar, clock, utc } from '../services/time'

const field = (data: FormData, key: string) => String(data.get(key) ?? '')
const weekdays = [[1, 'T2'], [2, 'T3'], [3, 'T4'], [4, 'T5'], [5, 'T6'], [6, 'T7'], [0, 'CN']] as const
const stamp = (value: string) => calendar.format(new Date(value)) + ' · ' + clock.format(new Date(value)) + ' ICT'

function List({ children, empty }: { children: ReactNode[]; empty: string }) {
  return children.length ? <ul className="records module-records">{children}</ul> : <Empty>{empty}</Empty>
}

function Row({ title, meta, children }: { title: string; meta: string; children?: ReactNode }) {
  return <li><span className="record-main"><strong>{title}</strong><small>{meta}</small></span>{children}</li>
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
  const [removingFingerprint, setRemovingFingerprint] = useState<number>()
  const [removingPin, setRemovingPin] = useState<string>()
  const [formOpen, setFormOpen] = useState(false)
  const [scheduledUser, setScheduledUser] = useState('')
  const [scheduleId, setScheduleId] = useState('')
  const [removingPermission, setRemovingPermission] = useState<string>()
  const [mutationError, setMutationError] = useState('')
  const [deleting, setDeleting] = useState(false)
  const [lockdown, setLockdown] = useState<{ mode: Mode; dual: boolean }>()
  const [requestState, setRequestState] = useState<'ready' | 'loading' | 'error'>('ready')
  const { door, people } = data
  const name = (id: string) => people.find(person => person.id === id)?.name ?? id
  const peopleWithAccess = people.filter(person => data.permissions.some(item => item.userId === person.id && item.allow))
  const uartFingerprint = /^(as608-esp32\/|wokwi-esp32\/as608-)/.test(door.firmware ?? '')
  const pendingEnroll = data.enrollment?.status === 'PENDING'
  const deviceOnline = door.online && browserOnline && !data.stale
  const selectedSchedule = data.schedules.find(item => simulator ? item.userId === scheduledUser : item.id === scheduleId)

  async function deleteSchedule(id: string) {
    setDeleting(true)
    setMutationError('')
    try {
      await service.removeSchedule?.(id)
      if (id === scheduleId) {
        setScheduleId('')
        setScheduledUser('')
      }
    } catch (error) {
      setMutationError(error instanceof Error ? error.message : 'Không thể xóa khung giờ.')
    } finally {
      setDeleting(false)
    }
  }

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

  const refreshAction = service.refresh && <button className="secondary" disabled={deleting} onClick={() => { void runAction(() => service.refresh!()) }}>Làm mới</button>
  const tempUsers = people.filter(person => person.active && (data.fingerprints.some(fp => fp.userId === person.id) || (data.pins ?? []).some(pin => pin.userId === person.id)))
  const mutationFeedback = mutationError && <p className="padded form-error" role="alert">{mutationError}</p>

  switch (page) {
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
    case 'users':
      return <><Heading title="Người dùng" description="Quản lý hồ sơ và quyền sử dụng tài khoản truy cập." action={
        <button className="primary" onClick={() => { setEditing(undefined); setFormOpen(true) }}><Plus size={18} aria-hidden /> Thêm người dùng</button>} />
        <div className="panel"><List empty="Chưa có người dùng.">{people.map(person => <Row key={person.id} title={person.name} meta={person.code}>
          <Badge tone={person.active ? 'good' : 'neutral'}>{person.active ? 'Hoạt động' : 'Vô hiệu hóa'}</Badge>
          <button className="secondary" aria-label={'Sửa ' + person.name} onClick={() => { setEditing(person); setFormOpen(true) }}>Sửa</button>
        </Row>)}</List></div>
        {formOpen && <Modal title={editing ? 'Sửa người dùng' : 'Thêm người dùng'} onClose={() => setFormOpen(false)}>
          <Form submit={async values => {
            await service.savePerson({ id: editing?.id ?? crypto.randomUUID(), code: field(values, 'code'), name: field(values, 'name'), active: values.has('active') })
            setFormOpen(false)
          }}><label>Mã người dùng<input name="code" required maxLength={32} defaultValue={editing?.code} /></label>
            <label>Họ tên<input name="name" required maxLength={100} defaultValue={editing?.name} /></label>
            <label className="check"><input name="active" type="checkbox" defaultChecked={editing?.active ?? true} /> Đang hoạt động</label>
          </Form>
        </Modal>}
      </>
    case 'fingerprints':
      return <><Heading title="Vân tay" description={door.name + ' · ' + door.deviceId} />
        <div className="module-grid">
          <section className="panel"><div className="section-head"><h2>Vân tay đã liên kết</h2><Fingerprint size={20} aria-hidden /></div>
            <List empty="Chưa liên kết vân tay.">{data.fingerprints.map(fp => <Row key={fp.deviceId + fp.slot} title={name(fp.userId)} meta={'ID ' + fp.slot + ' · ' + fp.deviceId}>
              {uartFingerprint && service.deleteFingerprint && <button className="secondary"
                disabled={!deviceOnline || pendingEnroll || deleting || data.command?.status === 'PENDING'}
                onClick={() => { setMutationError(''); setRemovingFingerprint(fp.slot) }}>Xóa</button>}
            </Row>)}</List>
          </section>
          {removingFingerprint !== undefined && <Modal title="Xác nhận xóa vân tay"
            onClose={() => { if (!deleting) setRemovingFingerprint(undefined) }}>
            <p>Xóa ID {removingFingerprint} trên cảm biến và gỡ liên kết sau ACK.</p>
            {mutationFeedback}
            <div className="dialog-actions"><button className="secondary" disabled={deleting}
              onClick={() => setRemovingFingerprint(undefined)}>Hủy</button>
              <button className="danger" disabled={deleting || !deviceOnline || pendingEnroll}
                onClick={() => { void runAction(async () => {
                  await service.deleteFingerprint?.(removingFingerprint)
                  setRemovingFingerprint(undefined)
                }) }}>Xóa vân tay</button></div>
          </Modal>}
          <section className="panel padded"><h2>Đăng ký vân tay</h2><p>{simulator || door.virtual ? 'Chọn người dùng và ID trên cảm biến mô phỏng.' : 'Chọn người dùng và ID vị trí trên cảm biến.'} Liên kết xuất hiện sau khi thiết bị xác nhận.</p>
            <Form label="Bắt đầu đăng ký" disabled={!deviceOnline || pendingEnroll || data.command?.status === 'PENDING'} submit={values => service.enroll(field(values, 'user'), Number(values.get('slot')))}>
              <UserSelect people={people.filter(person => person.active)} /><label>ID vân tay<input type="number" name="slot" min="1" max="65535" step="1" required /></label>
            </Form>
            {!deviceOnline && <Notice>Đăng ký cần kết nối thiết bị đang hoạt động.</Notice>}
            {uartFingerprint && <Notice>AS608 yêu cầu đặt, nhấc và đặt lại cùng ngón tay theo LCD trong 60 giây.</Notice>}
            <CommandFeedback command={data.enrollment} enrollment={data.enrollment?.kind !== 'DELETE_FINGERPRINT'} simulated={Boolean(simulator || door.virtual)} />
          </section>
        </div>
      </>
    case 'pins':
      return <><Heading title="Mã PIN" description={door.name + ' · PIN 4–8 chữ số được băm HMAC, không lưu bản rõ.'} action={refreshAction} />
        {mutationFeedback}
        <div className="module-grid">
          <section className="panel"><div className="section-head"><h2>Người dùng đã đặt PIN</h2><Hash size={20} aria-hidden /></div>
            <List empty="Chưa có người dùng nào đặt mã PIN.">{(data.pins ?? []).map(pin => <Row key={pin.userId} title={name(pin.userId)} meta={door.name + ' · Cập nhật ' + stamp(pin.updatedAt)}>
              {service.removePin && <button className="secondary" disabled={deleting} onClick={() => { setMutationError(''); setRemovingPin(pin.userId) }}>Gỡ</button>}
            </Row>)}</List>
          </section>
          <section className="panel padded"><h2>Cấp / Đổi mã PIN</h2><p>Gán mã PIN riêng theo cửa. Thiết bị dùng HMAC-SHA256 để xác thực trực tuyến và ngoại tuyến.</p>
            <Form label="Lưu mã PIN" submit={values => service.savePin!(field(values, 'user'), field(values, 'pin'))}>
              <UserSelect people={people.filter(person => person.active)} />
              <label>Mã PIN (4–8 chữ số)<input type="password" inputMode="numeric" pattern="\d{4,8}" minLength={4} maxLength={8} autoComplete="new-password" name="pin" required /></label>
            </Form>
            <Notice>Trên bàn phím 4×4: bấm số 0–9, bấm * để xóa 1 ký tự, bấm # để gửi, bấm A–D để xóa toàn bộ.</Notice>
          </section>
        </div>
        {removingPin && <Modal title="Xác nhận gỡ mã PIN" onClose={() => { if (!deleting) setRemovingPin(undefined) }}>
          <p>Gỡ mã PIN của {name(removingPin)} tại {door.name}?</p>
          {mutationFeedback}
          <div className="dialog-actions"><button className="secondary" disabled={deleting} onClick={() => setRemovingPin(undefined)}>Hủy</button>
            <button className="danger" disabled={deleting} onClick={() => { void runAction(async () => { await service.removePin?.(removingPin); setRemovingPin(undefined) }) }}>Gỡ mã PIN</button>
          </div>
        </Modal>}
      </>
    case 'permissions':
      return <><Heading title="Phân quyền" description={door.name + ' · Từ chối được ưu tiên khi kiểm tra quyền.'} />
        <div className="module-grid"><section className="panel"><div className="section-head"><h2>Quyền hiện tại</h2></div>
          <List empty="Chưa cấu hình quyền.">{data.permissions.map(item => <Row key={item.userId} title={name(item.userId)} meta={door.name}><Badge tone={item.allow ? 'good' : 'bad'}>{item.allow ? 'Cho phép' : 'Từ chối'}</Badge>{service.removePermission && <button className="secondary" aria-label={'Gỡ quyền của ' + name(item.userId)} onClick={() => setRemovingPermission(item.userId)}>Gỡ</button>}</Row>)}</List>
        </section><section className="panel padded"><h2>Cập nhật quyền</h2><Form submit={values => service.savePermission(field(values, 'user'), values.get('policy') === 'allow')}>
          <UserSelect people={people} /><label>Quyền vào cửa<select name="policy"><option value="allow">Cho phép</option><option value="deny">Từ chối</option></select></label>
        </Form></section></div>
        {removingPermission && <Modal title="Gỡ quyền vào cửa" onClose={() => setRemovingPermission(undefined)}>
          <p>Gỡ quyền của {name(removingPermission)} và xóa các khung giờ gắn với quyền này.</p>
          <Form label="Xác nhận gỡ quyền" submit={async () => {
            await service.removePermission?.(removingPermission)
            setRemovingPermission(undefined)
          }}>{null}</Form>
        </Modal>}
      </>
    case 'schedules':
      return <><Heading title="Lịch truy cập" description="Giờ Việt Nam · Bao gồm giờ bắt đầu, loại trừ giờ kết thúc." />
        <div className="module-grid"><section className="panel"><div className="section-head"><h2>Lịch đã cấu hình</h2></div>
          <List empty="Chưa có lịch truy cập.">{data.schedules.map(item => <Row key={item.id ?? item.userId} title={name(item.userId)} meta={weekdays.filter(([id]) => item.days.includes(id)).map(([, label]) => label).join(', ') + ' · ' + item.start + '–' + item.end}>
            {item.id && <><button className="secondary" onClick={() => { setScheduledUser(item.userId); setScheduleId(item.id!) }}>Sửa</button><button className="secondary" disabled={deleting} onClick={() => { void deleteSchedule(item.id!) }}>Xóa</button></>}
          </Row>)}</List>
          {mutationError && <p className="padded form-error" role="alert">{mutationError}</p>}
        </section><section className="panel padded"><h2>{simulator || scheduleId ? 'Cập nhật khung giờ' : 'Thêm khung giờ'}</h2>
          {scheduleId && <button className="text-link" onClick={() => setScheduleId('')}>Thêm khung giờ khác</button>}
          <label>Người dùng<select value={scheduledUser} disabled={Boolean(scheduleId)} onChange={event => { setScheduledUser(event.target.value); setScheduleId('') }}><option value="">Chọn người dùng có quyền</option>{peopleWithAccess.map(person => <option key={person.id} value={person.id}>{person.name}</option>)}</select></label>
          {scheduledUser && <Form key={scheduledUser + scheduleId} submit={async values => {
            await service.saveSchedule({ id: scheduleId || undefined, userId: scheduledUser, doorId: door.id, days: values.getAll('day').map(Number), start: field(values, 'start'), end: field(values, 'end') })
            if (!simulator) { setScheduledUser(''); setScheduleId('') }
          }}>
            <fieldset><legend>Ngày trong tuần</legend><div className="day-picker">{weekdays.map(([id, label]) => <label key={id} className="check"><input type="checkbox" name="day" value={id} defaultChecked={selectedSchedule?.days.includes(id)} /> {label}</label>)}</div></fieldset>
            <label>Bắt đầu<input type="time" name="start" defaultValue={selectedSchedule?.start} required /></label>
            <label>Kết thúc<input type="time" name="end" defaultValue={selectedSchedule?.end} required /></label>
          </Form>}
        </section></div>
      </>
    case 'temporary-access':
      return <><Heading title="Quyền tạm thời" description={'Cấp quyền theo khoảng thời gian tại ' + door.name + ' (giờ Việt Nam).'} action={refreshAction} />
        {mutationFeedback}
        <div className="module-grid"><section className="panel"><div className="section-head"><h2>Quyền đã cấp</h2></div>
          <List empty="Chưa có quyền tạm thời.">{data.temporary.map(grant => {
            const state = grant.revoked ? 'Đã thu hồi' : now > Date.parse(grant.end) ? 'Hết hạn' : now < Date.parse(grant.start) ? 'Chưa hiệu lực' : 'Đang hiệu lực'
            return <Row key={grant.id} title={name(grant.userId)} meta={stamp(grant.start) + ' → ' + stamp(grant.end)}><Badge>{state}</Badge>
              {!grant.revoked && now <= Date.parse(grant.end) && <button className="secondary" disabled={deleting} onClick={() => { void runAction(() => service.revokeTemporary(grant.id)) }}>Thu hồi</button>}
            </Row>
          })}</List>
        </section><section className="panel padded"><h2>Cấp quyền tạm thời</h2>{!tempUsers.length && <Notice>Cần người dùng đang hoạt động với vân tay hoặc mã PIN đã thiết lập.</Notice>}<Form disabled={!tempUsers.length} submit={values => service.saveTemporary(field(values, 'user'), utc(field(values, 'start')), utc(field(values, 'end')))}>
          <UserSelect people={tempUsers} /><label>Bắt đầu<input type="datetime-local" name="start" required /></label><label>Hết hạn<input type="datetime-local" name="end" required /></label>
        </Form></section></div>
      </>
    case 'alerts':
      return <><Heading title="Cảnh báo" description={simulator ? 'Theo dõi và xử lý sự kiện của thiết bị mẫu.' : 'Theo dõi cảnh báo từ luật truy cập và báo cáo cảm biến.'} action={refreshAction} />{mutationFeedback}<section className="panel"><List empty="Chưa có cảnh báo.">{data.alerts.map(alert =>
        <Row key={alert.id} title={alert.title} meta={alert.reason + ' · ' + stamp(alert.at)}>
          <Badge tone={alert.resolved ? 'good' : 'warn'}>{alert.resolved ? 'Đã xử lý' : 'Đang mở'}</Badge>
          <EvidenceList evidence={alert.evidence} />
          {!alert.resolved && (alert.reason === 'DOOR_LEFT_OPEN' ? <small>Chờ cảm biến báo cửa đóng</small> : <button className="secondary" disabled={deleting} onClick={() => { void runAction(() => service.resolveAlert(alert.id)) }}>Xác nhận xử lý</button>)}
        </Row>,
      )}</List></section></>
    case 'security':
      return <><Heading title="Bảo mật" description={'Chính sách hiện tại của ' + door.name + '.'} action={refreshAction} />{mutationFeedback}<div className="module-grid">
        <section className="panel padded"><h2>Chế độ đang áp dụng</h2><Badge tone={door.mode === 'LOCKDOWN' ? 'bad' : door.mode === 'ELEVATED' ? 'warn' : 'good'}>{door.mode}</Badge>
          <p>{door.mode === 'LOCKDOWN' ? 'Đang chặn các yêu cầu truy cập.' : door.dual || door.mode === 'ELEVATED' ? 'Yêu cầu hai người xác nhận.' : 'Áp dụng quyền và khung giờ truy cập.'}</p>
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
        <section className="panel padded"><h2>Cập nhật chính sách</h2><Form key={door.mode + String(door.dual)} disabled={deleting} submit={async values => {
          const next = { mode: field(values, 'mode') as Mode, dual: values.has('dual') }
          if (next.mode === 'LOCKDOWN' && door.mode !== 'LOCKDOWN') setLockdown(next)
          else await service.setSecurity(next.mode, next.dual)
        }}><label>Chế độ<select name="mode" defaultValue={door.mode ?? 'NORMAL'}><option value="NORMAL">Bình thường</option><option value="ELEVATED">Tăng cường</option><option value="LOCKDOWN">Phong tỏa</option></select></label>
          <label className="check"><input name="dual" type="checkbox" defaultChecked={door.dual} /> Yêu cầu hai người xác nhận</label>
        </Form></section></div>
        {lockdown && <Modal title="Xác nhận phong tỏa" onClose={() => setLockdown(undefined)}>
          <p>{simulator ? 'Chế độ này chặn truy cập và mở khóa từ xa trong phiên mô phỏng.' : 'Chế độ này chặn các yêu cầu truy cập tại cửa cho đến khi quản trị viên đổi chính sách.'}</p>{mutationFeedback}<div className="dialog-actions">
            <button className="secondary" onClick={() => setLockdown(undefined)}>Hủy</button><button className="danger" disabled={deleting} onClick={() => { void runAction(async () => { await service.setSecurity(lockdown.mode, lockdown.dual); setLockdown(undefined) }) }}>Bật phong tỏa</button>
          </div>
        </Modal>}
      </>
    case 'audit':
      return <><Heading title="Nhật ký kiểm toán" description="Thao tác của quản trị viên mẫu." /><div className="panel"><List empty="Chưa có thao tác quản trị.">{data.audit.map(item => <Row key={item.id} title={item.action} meta={[item.target, item.actor, stamp(item.at)].filter(Boolean).join(' · ')} />)}</List></div></>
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
          <Form label="Mở bằng mã PIN mẫu" disabled={!door.online} submit={values => simulator.submitPin(field(values, 'pin'))}>
            <label>Mã PIN (4–8 chữ số)<input type="password" inputMode="numeric" pattern="\d{4,8}" minLength={4} maxLength={8} name="pin" defaultValue="1234" required /></label>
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
