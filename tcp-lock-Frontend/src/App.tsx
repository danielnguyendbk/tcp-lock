import { useEffect, useState, useSyncExternalStore } from 'react'
import { Link, NavLink, Navigate, Route, Routes, useLocation, useNavigate, useParams } from 'react-router-dom'
import {
  Activity, ArrowDownToLine, Bell, CalendarDays, ChevronRight, ClipboardList,
  DoorClosed, Fingerprint, FlaskConical, History, House, KeyRound, LockKeyhole,
  Settings, Shield, Timer, UserRound, Users, Wifi,
} from 'lucide-react'
import { MockAccess } from './mocks/access'
import { Badge, Form, Heading, Notice } from './components/ui'
import { Dashboard } from './pages/Dashboard'
import { Modules } from './pages/Modules'
import { Logs } from './pages/Logs'
import { ApiAccess } from './services/api-access'
import type { AccessService, Snapshot } from './types/access'

const api = import.meta.env.MODE === 'api' ? new ApiAccess() : null
const simulator = api ? null : new MockAccess()
const service: AccessService = api ?? simulator!
const nav = [
  { to: '/', label: 'Tổng quan', icon: House },
  { to: '/doors', label: 'Cửa', icon: DoorClosed },
  { to: '/devices', label: 'Thiết bị', icon: Wifi },
  { to: '/users', label: 'Người dùng', icon: Users },
  { to: '/fingerprints', label: 'Vân tay', icon: Fingerprint },
  { to: '/permissions', label: 'Phân quyền', icon: KeyRound },
  { to: '/schedules', label: 'Lịch truy cập', icon: CalendarDays },
  { to: '/temporary-access', label: 'Quyền tạm thời', icon: Timer },
  { to: '/logs', label: 'Nhật ký', icon: History },
  { to: '/alerts', label: 'Cảnh báo', icon: Bell },
  { to: '/security', label: 'Bảo mật', icon: Shield },
  { to: '/audit', label: 'Kiểm toán', icon: ClipboardList },
  { to: '/settings', label: 'Tài khoản', icon: Settings },
  { to: '/simulator', label: 'Bộ mô phỏng', icon: FlaskConical },
]

type InstallEvent = Event & { prompt(): Promise<void>; userChoice: Promise<{ outcome: string }> }

function Brand() {
  return <Link to="/" className="brand"><span><LockKeyhole size={22} aria-hidden /></span><strong>TCP Lock<small>Kiểm soát ra vào</small></strong></Link>
}

export function App() {
  const data = useSyncExternalStore(service.subscribe, service.read)
  const [signedIn, setSignedIn] = useState(() => !api && sessionStorage.getItem('tcp-lock-demo') === '1')
  const [loadingSession, setLoadingSession] = useState(Boolean(api))
  const [sessionError, setSessionError] = useState('')
  const [sessionAttempt, setSessionAttempt] = useState(0)
  const [browserOnline, setBrowserOnline] = useState(navigator.onLine)
  const [install, setInstall] = useState<InstallEvent>()
  const [now, setNow] = useState(Date.now)
  const location = useLocation()
  const navigate = useNavigate()
  useEffect(() => {
    if (!api) return
    let current = true
    api.restore().catch(error => {
      if (current) setSessionError(error instanceof Error ? error.message : 'Không thể xác minh phiên.')
    }).finally(() => {
      if (current) setLoadingSession(false)
    })
    return () => { current = false }
  }, [sessionAttempt])
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    const heartbeat = window.setInterval(() => simulator?.heartbeat(), 10_000)
    const connection = () => {
      setBrowserOnline(navigator.onLine)
      if (!navigator.onLine) simulator?.setOnline(false)
    }
    connection()
    const pwaPrompt = (event: Event) => {
      event.preventDefault()
      setInstall(event as InstallEvent)
    }
    const installed = () => setInstall(undefined)
    window.addEventListener('online', connection)
    window.addEventListener('offline', connection)
    window.addEventListener('beforeinstallprompt', pwaPrompt)
    window.addEventListener('appinstalled', installed)
    return () => {
      clearInterval(timer)
      clearInterval(heartbeat)
      window.removeEventListener('online', connection)
      window.removeEventListener('offline', connection)
      window.removeEventListener('beforeinstallprompt', pwaPrompt)
      window.removeEventListener('appinstalled', installed)
    }
  }, [])
  useEffect(() => { window.scrollTo(0, 0) }, [location.pathname])

  async function signOut() {
    if (api) await api.logout()
    else {
      simulator?.setOnline(false)
      sessionStorage.removeItem('tcp-lock-demo')
      setSignedIn(false)
    }
    navigate('/login', { replace: true })
  }

  if (loadingSession) return <main className="login"><p role="status">Đang kiểm tra phiên đăng nhập…</p></main>

  if (!(api ? data : signedIn)) {
    if (location.pathname !== '/login') return <Navigate to="/login" replace state={{ returnTo: location.pathname }} />
    return <main className="login">
      <div className="login-shell">
        <section className="login-aside" aria-hidden="true">
          <Brand />
          <div className="login-pitch">
            <span className="login-eyebrow"><Shield size={14} aria-hidden /> Hệ thống IoT bảo mật</span>
            <h2>Quản lý ra vào vân tay tập trung</h2>
            <p>Theo dõi cảm biến cửa, trạng thái chốt, phân quyền theo lịch và nhật ký kiểm toán theo thời gian thực.</p>
          </div>
          <ul className="login-features">
            <li><Fingerprint size={17} aria-hidden /><span>Chỉ lưu ID vân tay theo thiết bị, không lưu mẫu ảnh</span></li>
            <li><Wifi size={17} aria-hidden /><span>Kết nối MQTT 5/TLS, xác thực từng thiết bị riêng</span></li>
            <li><History size={17} aria-hidden /><span>Kiểm toán đầy đủ mọi thay đổi và lệnh mở từ xa</span></li>
          </ul>
        </section>
        <div className="login-card">
          <Brand />
          <Badge tone="blue">{api ? 'Quản trị hệ thống' : 'Môi trường mô phỏng'}</Badge>
          <h1>Đăng nhập</h1>
          <p>{api ? 'Sử dụng tài khoản quản trị để điều khiển và giám sát cửa.' : 'Trải nghiệm bảng điều khiển với thiết bị và tài khoản mẫu.'}</p>
          {api ? <>
            {sessionError && <><p className="form-error" role="alert">Không tải được phiên. {sessionError}</p><button className="secondary" onClick={() => {
              setSessionError('')
              setLoadingSession(true)
              setSessionAttempt(sessionAttempt + 1)
            }}>Kết nối lại</button></>}
            <Form label="Đăng nhập" submit={async fields => {
              await api.login(String(fields.get('username')), String(fields.get('password')))
              setSessionError('')
            }}>
              <label>Tên đăng nhập<input name="username" autoComplete="username" placeholder="vd. admin" required maxLength={64} /></label>
              <label>Mật khẩu<input name="password" type="password" autoComplete="current-password" placeholder="Nhập mật khẩu quản trị" required maxLength={256} /></label>
            </Form>
          </> : <>
            <button className="primary" onClick={() => {
              sessionStorage.setItem('tcp-lock-demo', '1')
              setSignedIn(true)
              simulator?.setOnline(navigator.onLine)
            }}>Vào với vai trò quản trị viên mẫu <ChevronRight size={18} aria-hidden /></button>
          </>}
          <div className="login-foot">
            <span>TCP Lock · Kiểm soát ra vào</span>
            <span>Asia/Ho_Chi_Minh</span>
          </div>
        </div>
      </div>
    </main>
  }

  if (location.pathname === '/login') return <Navigate to={location.state?.returnTo ?? '/'} replace />
  if (!data) return null

  const mobileNav = [nav[0], nav[2], nav[8], nav[12]]
  return <div className="shell">
    <a href="#main" className="skip">Đến nội dung chính</a>
    <aside className="sidebar"><Brand /><nav aria-label="Điều hướng chính">
      {nav.filter(item => simulator || item.to !== '/simulator').map(({ to, label, icon: Icon }, index) => <div key={to}>
        {(index === 0 || index === 3 || index === 8 || index === 12) && <p className="nav-group">{({ 0: 'Vận hành', 3: 'Truy cập', 8: 'Giám sát', 12: 'Hệ thống' })[index]}</p>}
        <NavLink to={to} end={to === '/'}><Icon size={17} aria-hidden />{label}</NavLink>
      </div>)}
    </nav></aside>
    <div className="workspace">
      <header className="topbar"><div className="desktop-crumb"><Activity size={18} aria-hidden /><span>Bảng điều khiển</span></div><div className="mobile-brand"><Brand /></div>
        <div className="top-actions">
          <Badge tone="blue">{api ? 'Kết nối API' : <><FlaskConical size={14} aria-hidden /> Mô phỏng</>}</Badge>
          {install && <button className="icon-button" aria-label="Cài đặt TCP Lock" onClick={async () => {
            await install.prompt()
            await install.userChoice
            setInstall(undefined)
          }}><ArrowDownToLine size={19} /></button>}
          <Link to="/alerts" className="icon-button notification" aria-label="Cảnh báo"><Bell size={19} aria-hidden />{data.alerts.some(item => !item.resolved) && <i />}</Link>
          <Link to="/settings" className="avatar" aria-label={api ? 'Tài khoản quản trị viên' : 'Tài khoản quản trị viên mẫu'}><UserRound size={18} aria-hidden /></Link>
        </div>
      </header>
      <main id="main" className="content" tabIndex={-1}>
        {!browserOnline && <Notice>Trình duyệt ngoại tuyến. Thao tác với thiết bị đang tạm dừng.</Notice>}
        {api && browserOnline && data.stale && <Notice>Đang kết nối lại cập nhật thiết bị. Dữ liệu hiển thị có thể đã cũ.</Notice>}
        <Routes>
          <Route index element={<Dashboard data={data} service={service} now={now} live={Boolean(api)} stale={Boolean(api) && (!browserOnline || data.stale)} />} />
          <Route path="/doors" element={<Doors data={data} />} />
          <Route path="/doors/:id" element={<DoorDetail data={data} now={now} stale={Boolean(api) && (!browserOnline || data.stale)} />} />
          <Route path="/logs" element={<Logs data={data} service={service} />} />
          {nav.slice(2).filter(item => item.to !== '/settings' && item.to !== '/logs' && (simulator || item.to !== '/simulator')).map(item => <Route key={item.to} path={item.to} element={<Modules key={item.to} page={item.to.slice(1)} data={data} service={service} simulator={simulator} now={now} browserOnline={browserOnline} />} />)}
          <Route path="/settings" element={<><Heading title="Tài khoản" description={api ? 'Phiên quản trị đang hoạt động' : 'Phiên trải nghiệm trên trình duyệt này'} />
            <div className="panel form"><h2>{api?.username() ?? 'Quản trị viên mẫu'}</h2><p>Múi giờ hiển thị và lịch truy cập · Asia/Ho_Chi_Minh</p><p>Cài PWA qua menu trình duyệt khi trình duyệt hỗ trợ.</p><Link className="text-link" to="/audit">Nhật ký kiểm toán <ChevronRight size={16} aria-hidden /></Link><Form submit={signOut} label={api ? 'Đăng xuất' : 'Thoát phiên mô phỏng'}>{null}</Form></div></>} />
          <Route path="*" element={<><Heading title="Không tìm thấy trang" /><Link className="secondary" to="/">Về tổng quan</Link></>} />
        </Routes>
      </main>
    </div>
    <nav className="bottom-nav" aria-label="Điều hướng di động">
      {mobileNav.map(({ to, label, icon: Icon }) => <NavLink key={to} to={to} end={to === '/'}><Icon size={20} aria-hidden />{label}</NavLink>)}
    </nav>
  </div>
}

function Doors({ data }: { data: Snapshot }) {
  return <><Heading title="Cửa" description="Theo dõi các cửa trong khu vực quản lý." />
    <Link className="panel door-link" to={'/doors/' + data.door.id}><span className="tile-icon"><DoorClosed size={22} aria-hidden /></span>
      <span><strong>{data.door.name}</strong><small>{data.door.location} · {data.door.id}</small></span>
      <Badge tone={data.door.online && !data.stale ? 'good' : 'warn'}>{data.door.online && !data.stale ? 'Trực tuyến' : data.door.lastSeen ? 'Dữ liệu cũ' : 'Chưa nhận telemetry'}</Badge><ChevronRight size={18} aria-hidden />
    </Link></>
}

function DoorDetail({ data, now, stale }: { data: Snapshot; now: number; stale?: boolean }) {
  const { id } = useParams()
  if (id !== data.door.id) return <><Heading title="Không tìm thấy cửa" /><Link to="/doors">Về danh sách cửa</Link></>
  return <Dashboard data={data} service={service} now={now} detail live={Boolean(api)} stale={stale} />
}

