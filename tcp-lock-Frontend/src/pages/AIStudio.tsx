import { useCallback, useEffect, useState } from 'react'
import {
  Activity, Camera, CameraOff, Cpu, Eye, FlaskConical, Play, Pause, RefreshCw, ShieldAlert, Trash2, UserCheck, Video,
} from 'lucide-react'
import { Badge, Empty, Form, Heading, Notice, reasonText } from '../components/ui'
import { aiApi } from '../services/api-ai'
import { calendar, clock } from '../services/time'
import type { Snapshot } from '../types/access'
import type {
  AIConfigDTO,
  AIMetricsDTO,
  AIStatusDTO,
  CameraSourceMode,
  FaceEnrollResponse,
  FaceVerificationMode,
  FaceVerifyTestResponse,
} from '../types/ai'

type AITab = 'monitoring' | 'face' | 'events' | 'simulation' | 'performance'

const TAB_LABELS: { id: AITab; label: string }[] = [
  { id: 'monitoring', label: 'Giám sát Camera' },
  { id: 'face', label: 'Khuôn mặt (1:1)' },
  { id: 'events', label: 'Sự kiện AI' },
  { id: 'simulation', label: 'Điều khiển mô phỏng' },
  { id: 'performance', label: 'Hiệu năng Edge' },
]

const SOURCE_LABELS: Record<string, string> = {
  VIDEO_SIMULATION: 'Video Simulation',
  SYNTHETIC_SIMULATION: 'Synthetic Simulation',
  LIVE_CAMERA: 'Live Camera',
}

const SAMPLE_OPTIONS = [
  { value: 'lena.jpg', label: 'Mẫu chân dung A (lena.jpg)' },
  { value: 'messi5.jpg', label: 'Mẫu chân dung B (messi5.jpg)' },
  { value: 'sface_demo_left', label: 'Mẫu chân dung C (sface_demo_left)' },
]

function makeInitialMockStatus(doorId: string): AIStatusDTO {
  return {
    doorId,
    config: {
      aiEnabled: false,
      faceVerificationMode: 'FINGERPRINT_ONLY',
      faceThreshold: 0.4,
      personConfidence: 0.45,
      loiteringSeconds: 10,
      tailgatingWindowSeconds: 15,
      idleFps: 2,
      activeFps: 10,
      evidenceEnabled: true,
    },
    camera: {
      cameraId: 'CAM-SIM-001',
      name: 'Camera mô phỏng giao diện (M1)',
      mode: 'synthetic_events',
      sourceType: 'SYNTHETIC_SIMULATION',
      online: true,
      paused: false,
      speed: 1,
      captureFps: 0,
      bandwidthKbps: null,
      lastFrameAt: new Date().toISOString(),
      lastError: null,
      roi: [0.05, 0.05, 0.95, 0.95],
      virtualLine: [[0.05, 0.55], [0.95, 0.55]],
    },
    workerState: 'DISABLED',
    runtimeName: 'm1-ui-sandbox',
    personCount: 0,
    tracks: [],
    accessSession: null,
    metrics: null,
    faceTemplates: [],
    faceEnrollments: [],
    faceVerifications: [],
    events: [],
  }
}

export function AIStudio({ data, live }: { data: Snapshot; live: boolean }) {
  const [tab, setTab] = useState<AITab>('monitoring')
  const [status, setStatus] = useState<AIStatusDTO | null>(() => (live ? null : makeInitialMockStatus(data.door.id)))
  const [metricsHistory, setMetricsHistory] = useState<AIMetricsDTO[]>([])
  const [loading, setLoading] = useState(live)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [feedback, setFeedback] = useState('')
  const [previewTick, setPreviewTick] = useState(0)
  const [enrollResult, setEnrollResult] = useState<FaceEnrollResponse | null>(null)
  const [verifyResult, setVerifyResult] = useState<FaceVerifyTestResponse | null>(null)
  const [selectedUserId, setSelectedUserId] = useState(() => data.people[0]?.id ?? '')
  const [sampleKey, setSampleKey] = useState('lena.jpg')
  const [useCameraFrame, setUseCameraFrame] = useState(false)

  const refresh = useCallback(async () => {
    if (!live) return
    try {
      const [nextStatus, nextMetrics] = await Promise.all([
        aiApi.getStatus(data.door.id),
        aiApi.getMetrics(25, data.door.id),
      ])
      setStatus(nextStatus)
      setMetricsHistory(nextMetrics)
      setError('')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Không tải được trạng thái AI.')
    } finally {
      setLoading(false)
    }
  }, [data.door.id, live])

  useEffect(() => {
    if (!live) return
    void refresh()
    const timer = window.setInterval(() => {
      void refresh()
    }, 2000)
    return () => window.clearInterval(timer)
  }, [live, refresh])

  useEffect(() => {
    if (!live || !status?.config.aiEnabled || !status.camera.online) return
    const imgTimer = window.setInterval(() => {
      setPreviewTick(t => t + 1)
    }, 900)
    return () => window.clearInterval(imgTimer)
  }, [live, status?.config.aiEnabled, status?.camera.online])

  useEffect(() => {
    if (!selectedUserId && data.people[0]?.id) {
      setSelectedUserId(data.people[0].id)
    }
  }, [data.people, selectedUserId])

  const personName = (id?: string | null) => data.people.find(p => p.id === id)?.name ?? id ?? '—'

  async function runCommand(fn: () => Promise<void>, successMessage: string) {
    setBusy(true)
    setError('')
    setFeedback('')
    try {
      await fn()
      setFeedback(successMessage)
      if (live) await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Thao tác AI thất bại.')
    } finally {
      setBusy(false)
    }
  }

  function injectMockEvent(kind: string, personCount = 1, dwellSeconds?: number) {
    setStatus(prev => {
      if (!prev) return prev
      const nowIso = new Date().toISOString()
      const nextSession = kind === 'ACCESS_SESSION'
        ? { sessionId: 'SIM-SESS-' + Date.now(), triggerKind: 'SIMULATION', expectedEntries: 1, actualEntries: 0, actualExits: 0, status: 'ACTIVE' }
        : kind === 'TAILGATING_SUSPECTED'
          ? { sessionId: prev.accessSession?.sessionId ?? 'SIM-SESS', triggerKind: 'SIMULATION', expectedEntries: 1, actualEntries: 2, actualExits: 0, status: 'TAILGATING_SUSPECTED' }
          : prev.accessSession
      return {
        ...prev,
        config: { ...prev.config, aiEnabled: true },
        workerState: kind === 'TAILGATING_SUSPECTED' || kind === 'LOITERING_SUSPECTED' ? 'ALERT_ACTIVE' : 'PERSON_PRESENT',
        personCount,
        accessSession: nextSession,
        events: kind === 'ACCESS_SESSION' ? prev.events : [{
          id: 'SIM-EV-' + Date.now(),
          kind,
          severity: kind === 'TAILGATING_SUSPECTED' ? 'ALERT' : 'WARN',
          sourceType: 'SYNTHETIC_SIMULATION',
          trackId: 101,
          personCount,
          dwellSeconds: dwellSeconds ?? null,
          confidence: 0.9,
          occurredAt: nowIso,
        }, ...prev.events].slice(0, 20),
      }
    })
    setFeedback('Đã mô phỏng sự kiện trên UI (SYNTHETIC_SIMULATION).')
  }

  if (loading && !status) {
    return <><Heading title="Giám sát AI Edge" description="Đang tải cấu hình và trạng thái camera AI..." /><p role="status">Đang tải…</p></>
  }
  if (!status) {
    return <><Heading title="Giám sát AI Edge" /><Notice>{error || 'Chưa có dữ liệu AI.'}</Notice></>
  }

  const camOnline = status.camera.online
  const aiOn = status.config.aiEnabled
  const sourceBadgeTone = status.camera.sourceType === 'LIVE_CAMERA' ? 'good' : status.camera.sourceType === 'VIDEO_SIMULATION' ? 'blue' : 'warn'

  return <>
    <Heading
      title="Giám sát AI Edge"
      description={`Cửa ${data.door.name} (${data.door.id}) · Tách biệt kết quả mô phỏng tổng hợp, video replay và camera thực tế.`}
      action={<div className="ai-actions">
        <Badge tone={sourceBadgeTone}>{SOURCE_LABELS[status.camera.sourceType] ?? status.camera.sourceType}</Badge>
        <Badge tone={aiOn ? (camOnline ? 'good' : 'bad') : 'neutral'}>{aiOn ? status.workerState : 'AI ĐANG TẮT'}</Badge>
        {live && <button type="button" className="secondary" disabled={busy} onClick={() => void refresh()}><RefreshCw size={16} aria-hidden /> Làm mới</button>}
      </div>}
    />

    {!live && <Notice>Đang ở chế độ M1 Frontend Sandbox (SYNTHETIC_SIMULATION). Để chạy OpenCV YuNet/SFace/YOLOX thực trên CPU và ghi PostgreSQL, hãy khởi động Backend chế độ API.</Notice>}
    {error && <Notice>{error}</Notice>}
    {feedback && <div role="status" className="feedback executed">{feedback}</div>}

    <div className="ai-tabs" role="tablist" aria-label="Phân khu AI Edge">
      {TAB_LABELS.map(item => (
        <button
          key={item.id}
          type="button"
          role="tab"
          aria-selected={tab === item.id}
          className={'ai-tab' + (tab === item.id ? ' active' : '')}
          onClick={() => setTab(item.id)}
        >
          {item.label}
        </button>
      ))}
    </div>

    {tab === 'monitoring' && <div className="module-grid">
      <section className="panel padded">
        <div className="section-head" style={{ paddingInline: 0 }}>
          <h2>Luồng hình ảnh & Overlay</h2>
          <Badge tone={camOnline ? 'good' : 'bad'}>{camOnline ? status.camera.mode : 'CAMERA OFFLINE'}</Badge>
        </div>
        <div className="ai-preview-box">
          {live && aiOn && camOnline && status.camera.mode !== 'synthetic_events' ? (
            <img src={`/api/ai/preview.jpg?door_id=${encodeURIComponent(data.door.id)}&t=${previewTick}`} alt="Khung hình AI Edge kèm bounding box và vạch ảo" />
          ) : (
            <div style={{ padding: 20 }}>
              {!aiOn ? <CameraOff size={32} aria-hidden /> : <Video size={32} aria-hidden />}
              <p style={{ marginTop: 10, color: '#d7e7ff' }}>
                {!aiOn ? 'AI đang tắt (AI_ENABLED = false). Hệ thống khóa cửa vẫn hoạt động bình thường theo cơ chế IoT chuẩn.'
                  : !camOnline ? 'Camera đang ngoại tuyến (CAMERA_OFFLINE). Nếu đang bật xác thực khuôn mặt, hệ thống từ chối fail-closed.'
                    : status.camera.mode === 'synthetic_events' ? 'Đang ở chế độ Synthetic Events — không dùng khung hình video.'
                      : 'Chế độ Frontend Sandbox không kết nối trực tiếp ONNX Runtime.'}
              </p>
            </div>
          )}
        </div>
        <div className="ai-stat-grid spaced">
          <div className="ai-stat"><small>Số người</small><strong>{status.personCount}</strong></div>
          <div className="ai-stat"><small>Trạng thái AI</small><strong>{status.workerState}</strong></div>
          <div className="ai-stat"><small>Runtime</small><strong>{status.runtimeName}</strong></div>
          <div className="ai-stat"><small>Chế độ xác thực</small><strong>{status.config.faceVerificationMode}</strong></div>
        </div>
      </section>

      <section className="panel padded">
        <h2>Đối tượng đang theo dõi ({status.tracks.length})</h2>
        {status.tracks.length ? (
          <div className="ai-table-wrap spaced">
            <table className="ai-table">
              <thead><tr><th>Track</th><th>Trạng thái</th><th>Thời gian đứng</th><th>Trong ROI</th><th>Hướng di chuyển</th></tr></thead>
              <tbody>{status.tracks.map(t => (
                <tr key={t.trackId}>
                  <td>#{t.trackId}</td>
                  <td>{t.state}</td>
                  <td>{t.dwellSeconds.toFixed(1)}s</td>
                  <td>{t.inRoi ? 'Có' : 'Không'}</td>
                  <td>{t.direction}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        ) : <Empty>Chưa phát hiện người nào trong vùng theo dõi.</Empty>}

        <div className="security-inspection">
          <h2>Phiên truy cập & Tailgating gần nhất</h2>
          {status.accessSession ? (
            <div className="ai-stat-grid spaced">
              <div className="ai-stat"><small>Trạng thái phiên</small><strong>{status.accessSession.status}</strong></div>
              <div className="ai-stat"><small>Dự kiến vào</small><strong>{status.accessSession.expectedEntries}</strong></div>
              <div className="ai-stat"><small>Thực tế vào</small><strong>{status.accessSession.actualEntries}</strong></div>
              <div className="ai-stat"><small>Đi ra</small><strong>{status.accessSession.actualExits}</strong></div>
            </div>
          ) : <Empty>Chưa có phiên mở cửa nào đang kích hoạt bộ đếm Tailgating.</Empty>}
        </div>
      </section>
    </div>}

    {tab === 'face' && <div className="module-grid">
      <section className="panel padded">
        <h2>Đăng ký & Kiểm tra Khuôn mặt (1:1)</h2>
        <p>Sử dụng YuNet + SFace trên CPU để trích xuất embedding 128 chiều. Không lưu ảnh gốc vào DB (chỉ lưu vector đặc trưng chuẩn hóa).</p>
        <div className="form spaced">
          <label>Người dùng
            <select value={selectedUserId} onChange={e => setSelectedUserId(e.target.value)}>
              {data.people.filter(p => p.active).map(p => <option key={p.id} value={p.id}>{p.name} ({p.code})</option>)}
            </select>
          </label>
          <label>Nguồn ảnh mẫu
            <select value={useCameraFrame ? 'camera' : sampleKey} onChange={e => {
              if (e.target.value === 'camera') setUseCameraFrame(true)
              else { setUseCameraFrame(false); setSampleKey(e.target.value) }
            }}>
              {SAMPLE_OPTIONS.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
              <option value="camera">Chụp từ khung hình Camera hiện tại</option>
            </select>
          </label>
          <div className="ai-actions">
            <button type="button" className="primary" disabled={busy || !selectedUserId} onClick={() => {
              if (!live) {
                setStatus(prev => prev ? {
                  ...prev,
                  faceTemplates: [...prev.faceTemplates.filter(f => f.userId !== selectedUserId), {
                    userId: selectedUserId, doorId: prev.doorId, sampleCount: 1, avgQuality: 0.91, updatedAt: new Date().toISOString(),
                  }],
                } : prev)
                setFeedback('Đã lưu mẫu khuôn mặt trong Sandbox M1.')
                return
              }
              void runCommand(async () => {
                const res = await aiApi.enrollFace({
                  userId: selectedUserId,
                  sampleKey: useCameraFrame ? undefined : sampleKey,
                  fromCamera: useCameraFrame,
                  sampleIndex: 1,
                }, data.door.id)
                setEnrollResult(res)
              }, 'Đã xử lý đăng ký khuôn mặt.')
            }}><UserCheck size={16} aria-hidden /> Đăng ký khuôn mặt</button>

            <button type="button" className="secondary" disabled={busy || !selectedUserId} onClick={() => {
              if (!live) {
                const enrolled = status.faceTemplates.some(f => f.userId === selectedUserId)
                setVerifyResult({ matched: enrolled, reason: enrolled ? 'FACE_MATCHED' : 'FACE_NOT_ENROLLED', similarity: enrolled ? 0.88 : 0, threshold: 0.4, latencyMs: 12 })
                return
              }
              void runCommand(async () => {
                const res = await aiApi.verifyFaceTest({
                  userId: selectedUserId,
                  sampleKey: useCameraFrame ? undefined : sampleKey,
                  fromCamera: useCameraFrame,
                }, data.door.id)
                setVerifyResult(res)
              }, 'Đã hoàn tất kiểm thử đối chiếu 1:1.')
            }}><Eye size={16} aria-hidden /> Kiểm tra 1:1</button>
          </div>
          {enrollResult && <div className={'feedback ' + (enrollResult.status === 'COMPLETED' ? 'executed' : 'denied')}>
            <strong>Đăng ký: {enrollResult.status}</strong>
            <small>{reasonText[enrollResult.reason] ?? enrollResult.reason} · Quality {enrollResult.qualityScore.toFixed(2)} · {enrollResult.latencyMs} ms</small>
          </div>}
          {verifyResult && <div className={'feedback ' + (verifyResult.matched ? 'executed' : 'denied')}>
            <strong>Đối chiếu 1:1: {verifyResult.matched ? 'KHỚP' : 'TỪ CHỐI'}</strong>
            <small>{reasonText[verifyResult.reason] ?? verifyResult.reason} · Similarity {verifyResult.similarity.toFixed(3)} (ngưỡng {verifyResult.threshold.toFixed(2)}) · {verifyResult.latencyMs} ms</small>
          </div>}
        </div>
      </section>

      <section className="panel padded">
        <h2>Mẫu khuôn mặt đã đăng ký ({status.faceTemplates.length})</h2>
        {status.faceTemplates.length ? (
          <ul className="records module-records spaced">
            {status.faceTemplates.map(item => (
              <li key={item.userId}>
                <span className="record-main">
                  <strong>{personName(item.userId)}</strong>
                  <small>{item.sampleCount} mẫu · Chất lượng TB {item.avgQuality.toFixed(2)}</small>
                </span>
                <button type="button" className="secondary" disabled={busy} onClick={() => {
                  if (!live) {
                    setStatus(prev => prev ? { ...prev, faceTemplates: prev.faceTemplates.filter(f => f.userId !== item.userId) } : prev)
                    return
                  }
                  void runCommand(() => aiApi.removeFace(item.userId, data.door.id), 'Đã xóa mẫu khuôn mặt.')
                }}><Trash2 size={15} aria-hidden /> Xóa</button>
              </li>
            ))}
          </ul>
        ) : <Empty>Chưa có người dùng nào đăng ký khuôn mặt.</Empty>}

        <div className="security-inspection">
          <h2>Lịch sử kiểm tra 1:1 gần nhất</h2>
          {status.faceVerifications.length ? (
            <ul className="records module-records">
              {status.faceVerifications.slice(0, 6).map(v => (
                <li key={v.id}>
                  <span className="record-main">
                    <strong>{personName(v.userId)} · {reasonText[v.result] ?? v.result}</strong>
                    <small>{v.sourceType} · Similarity {v.similarity?.toFixed(3) ?? '—'} · {v.latencyMs.toFixed(1)} ms · {clock.format(new Date(v.createdAt))}</small>
                  </span>
                  <Badge tone={v.result === 'FACE_MATCHED' ? 'good' : 'bad'}>{v.result}</Badge>
                </li>
              ))}
            </ul>
          ) : <Empty>Chưa có lượt xác minh khuôn mặt nào.</Empty>}
        </div>
      </section>
    </div>}

    {tab === 'events' && <section className="panel padded">
      <div className="section-head" style={{ paddingInline: 0 }}>
        <h2>Dòng sự kiện An ninh AI</h2>
        <span>{status.events.length} bản ghi gần nhất</span>
      </div>
      {status.events.length ? (
        <ul className="records module-records">
          {status.events.map(ev => (
            <li key={ev.id}>
              <span className={'record-icon ' + (ev.severity === 'ALERT' ? 'denied' : ev.severity === 'WARN' ? 'pending' : 'granted')}>
                <ShieldAlert size={18} aria-hidden />
              </span>
              <span className="record-main">
                <strong>{reasonText[ev.kind] ?? ev.kind}</strong>
                <small>
                  {SOURCE_LABELS[ev.sourceType] ?? ev.sourceType}
                  {ev.trackId !== null && ev.trackId !== undefined ? ` · Track #${ev.trackId}` : ''}
                  {ev.personCount !== null && ev.personCount !== undefined ? ` · ${ev.personCount} người` : ''}
                  {ev.dwellSeconds !== null && ev.dwellSeconds !== undefined ? ` · ${ev.dwellSeconds.toFixed(1)}s` : ''}
                  {' · '}{calendar.format(new Date(ev.occurredAt))} {clock.format(new Date(ev.occurredAt))}
                </small>
                {ev.evidencePath && live && (
                  <a className="text-link" href={`/api/ai/evidence/${encodeURIComponent(ev.evidencePath.split(/[\\/]/).pop() ?? '')}`} target="_blank" rel="noreferrer">
                    Xem ảnh bằng chứng
                  </a>
                )}
              </span>
              <Badge tone={ev.severity === 'ALERT' ? 'bad' : ev.severity === 'WARN' ? 'warn' : 'blue'}>{ev.severity}</Badge>
            </li>
          ))}
        </ul>
      ) : <Empty>Chưa có sự kiện AI nào được ghi nhận.</Empty>}
    </section>}

    {tab === 'simulation' && <div className="module-grid">
      <section className="panel padded">
        <h2>Cấu hình AI & Chính sách</h2>
        <Form
          label="Lưu cấu hình AI"
          disabled={busy}
          submit={async fields => {
            const patch: Partial<AIConfigDTO> & { sourceMode?: CameraSourceMode } = {
              aiEnabled: fields.get('aiEnabled') === 'true',
              faceVerificationMode: String(fields.get('faceVerificationMode')) as FaceVerificationMode,
              sourceMode: String(fields.get('sourceMode')) as CameraSourceMode,
              faceThreshold: Number(fields.get('faceThreshold')),
              personConfidence: Number(fields.get('personConfidence')),
              loiteringSeconds: Number(fields.get('loiteringSeconds')),
              tailgatingWindowSeconds: Number(fields.get('tailgatingWindowSeconds')),
              idleFps: Number(fields.get('idleFps')),
              activeFps: Number(fields.get('activeFps')),
            }
            if (!live) {
              setStatus(prev => prev ? {
                ...prev,
                config: { ...prev.config, ...patch },
                camera: { ...prev.camera, mode: patch.sourceMode ?? prev.camera.mode },
                workerState: patch.aiEnabled ? 'IDLE' : 'DISABLED',
              } : prev)
              setFeedback('Đã cập nhật cấu hình AI (Sandbox M1).')
              return
            }
            await runCommand(() => aiApi.updateConfig(patch, data.door.id), 'Đã cập nhật cấu hình AI vào PostgreSQL.')
          }}
        >
          <label>Trạng thái AI Edge
            <select name="aiEnabled" defaultValue={String(status.config.aiEnabled)}>
              <option value="false">Tắt (AI_ENABLED = false · Giữ khóa cửa IoT thuần)</option>
              <option value="true">Bật (AI_ENABLED = true)</option>
            </select>
          </label>
          <label>Nguồn Camera Adapter
            <select name="sourceMode" defaultValue={status.camera.mode}>
              <option value="video_file">video_file (Video Replay vtest.avi / MP4)</option>
              <option value="image_sequence">image_sequence (Chuỗi ảnh thử nghiệm)</option>
              <option value="synthetic_events">synthetic_events (Mô phỏng sự kiện chuẩn xác)</option>
              <option value="esp32_cam">esp32_cam (ESP32-CAM HTTP JPEG/MJPEG — Phase 7)</option>
            </select>
          </label>
          <label>Chế độ xác thực khuôn mặt
            <select name="faceVerificationMode" defaultValue={status.config.faceVerificationMode}>
              <option value="FINGERPRINT_ONLY">Chỉ vân tay / PIN (Mặc định)</option>
              <option value="FINGERPRINT_AND_FACE">Vân tay + Khuôn mặt 1:1 (Fail-closed)</option>
              <option value="ADAPTIVE_FACE_REQUIRED">Adaptive (Bắt buộc khuôn mặt khi ELEVATED)</option>
            </select>
          </label>
          <label>Ngưỡng khớp khuôn mặt (Cosine)<input name="faceThreshold" type="number" step="0.02" min="0.2" max="0.8" defaultValue={status.config.faceThreshold} /></label>
          <label>Độ tin cậy phát hiện người<input name="personConfidence" type="number" step="0.05" min="0.25" max="0.9" defaultValue={status.config.personConfidence} /></label>
          <label>Ngưỡng đứng lâu Loitering (giây)<input name="loiteringSeconds" type="number" step="1" min="2" max="120" defaultValue={status.config.loiteringSeconds} /></label>
          <label>Cửa sổ kiểm tra Tailgating (giây)<input name="tailgatingWindowSeconds" type="number" step="1" min="3" max="60" defaultValue={status.config.tailgatingWindowSeconds} /></label>
          <label>Idle FPS / Active FPS (cách bằng số)<input name="idleFps" type="number" step="0.5" min="0.5" max="10" defaultValue={status.config.idleFps} /></label>
          <label>Active FPS tối đa<input name="activeFps" type="number" step="1" min="1" max="15" defaultValue={status.config.activeFps} /></label>
        </Form>
      </section>

      <section className="panel padded">
        <h2>Điều khiển Phát & Bơm Kịch bản Giả lập</h2>
        <div className="ai-actions spaced">
          <button type="button" className="secondary" disabled={busy || !aiOn} onClick={() => live ? void runCommand(() => aiApi.controlSimulation({ action: status.camera.paused ? 'resume' : 'pause' }, data.door.id), status.camera.paused ? 'Đã tiếp tục luồng.' : 'Đã tạm dừng luồng.') : undefined}>
            {status.camera.paused ? <><Play size={15} aria-hidden /> Tiếp tục</> : <><Pause size={15} aria-hidden /> Tạm dừng</>}
          </button>
          <button type="button" className="secondary" disabled={busy || !aiOn} onClick={() => live ? void runCommand(() => aiApi.controlSimulation({ action: 'reset' }, data.door.id), 'Đã đặt lại luồng từ đầu.') : undefined}>
            <RefreshCw size={15} aria-hidden /> Đặt lại
          </button>
          <button type="button" className="secondary" disabled={busy || !aiOn} onClick={() => live ? void runCommand(() => aiApi.controlSimulation({ action: 'set_speed', speed: status.camera.speed >= 2 ? 1 : 2 }, data.door.id), 'Đã đổi tốc độ phát.') : undefined}>
            Tốc độ {status.camera.speed}x
          </button>
          <button type="button" className="danger" disabled={busy || !aiOn} onClick={() => live ? void runCommand(() => aiApi.controlSimulation({ action: camOnline ? 'disconnect_camera' : 'reconnect_camera' }, data.door.id), camOnline ? 'Đã ngắt camera giả lập.' : 'Đã kết nối lại camera.') : undefined}>
            {camOnline ? <><CameraOff size={15} aria-hidden /> Ngắt Camera</> : <><Camera size={15} aria-hidden /> Kết nối lại</>}
          </button>
        </div>

        <div className="security-inspection">
          <h2>Kịch bản Synthetic Simulation</h2>
          <p>Dùng cho nguồn <code>synthetic_events</code> để kiểm thử deterministically luồng cảnh báo Loitering, Tailgating và Risk Engine.</p>
          <div className="ai-actions spaced">
            <button type="button" className="secondary" disabled={busy} onClick={() => live ? void runCommand(() => aiApi.controlSimulation({ action: 'trigger_access_session', expectedEntries: 1 }, data.door.id), 'Đã mở phiên truy cập hợp lệ (dự kiến 1 người).') : injectMockEvent('ACCESS_SESSION', 1)}>
              <FlaskConical size={15} aria-hidden /> Mở phiên (1 người)
            </button>
            <button type="button" className="secondary" disabled={busy} onClick={() => live ? void runCommand(() => aiApi.controlSimulation({ action: 'synthetic_event', eventKind: 'LOITERING_SUSPECTED', trackId: 201, personCount: 1, dwellSeconds: 18 }, data.door.id), 'Đã bơm sự kiện đứng lâu Loitering.') : injectMockEvent('LOITERING_SUSPECTED', 1, 18)}>
              <Activity size={15} aria-hidden /> Bơm Loitering (18s)
            </button>
            <button type="button" className="danger" disabled={busy} onClick={() => live ? void runCommand(() => aiApi.controlSimulation({ action: 'synthetic_event', eventKind: 'TAILGATING_SUSPECTED', trackId: 202, personCount: 2 }, data.door.id), 'Đã bơm sự kiện đi theo 2 người (Tailgating).') : injectMockEvent('TAILGATING_SUSPECTED', 2)}>
              <ShieldAlert size={15} aria-hidden /> Bơm Tailgating (2 người)
            </button>
          </div>
        </div>
      </section>
    </div>}

    {tab === 'performance' && <div className="dashboard-flow">
      <section className="panel padded">
        <h2>Chỉ số AI Edge hiện tại</h2>
        {status.metrics ? (
          <div className="ai-stat-grid spaced">
            <div className="ai-stat"><small>CPU tiến trình</small><strong>{status.metrics.cpuPercent.toFixed(1)}%</strong></div>
            <div className="ai-stat"><small>RAM tiến trình</small><strong>{status.metrics.ramMb.toFixed(1)} MB</strong></div>
            <div className="ai-stat"><small>Inference FPS</small><strong>{status.metrics.inferenceFps.toFixed(2)}</strong></div>
            <div className="ai-stat"><small>Độ trễ TB</small><strong>{status.metrics.latencyMs.toFixed(1)} ms</strong></div>
            <div className="ai-stat"><small>Capture FPS</small><strong>{status.metrics.captureFps.toFixed(2)}</strong></div>
            <div className="ai-stat"><small>Frame đã bỏ (Latest Buffer)</small><strong>{status.metrics.droppedFrames}</strong></div>
            <div className="ai-stat"><small>Hàng đợi</small><strong>{status.metrics.queueSize}</strong></div>
            <div className="ai-stat"><small>Băng thông ước tính</small><strong>{status.metrics.bandwidthKbps ? `${status.metrics.bandwidthKbps.toFixed(1)} kbps` : '—'}</strong></div>
          </div>
        ) : <Empty>Chưa có mẫu hiệu năng trực tiếp. Hãy bật AI Worker để đo thông số CPU/RAM/FPS thực tế.</Empty>}
      </section>

      <section className="panel padded">
        <div className="section-head" style={{ paddingInline: 0 }}>
          <h2>Lịch sử mẫu hiệu năng</h2>
          <Cpu size={18} aria-hidden />
        </div>
        {metricsHistory.length ? (
          <div className="ai-table-wrap">
            <table className="ai-table">
              <thead><tr><th>Thời gian</th><th>Trạng thái</th><th>CPU%</th><th>RAM MB</th><th>Infer FPS</th><th>Latency</th><th>Dropped</th></tr></thead>
              <tbody>{metricsHistory.map((m, idx) => (
                <tr key={m.recordedAt ?? idx}>
                  <td>{m.recordedAt ? clock.format(new Date(m.recordedAt)) : '—'}</td>
                  <td>{m.workerState ?? '—'}</td>
                  <td>{m.cpuPercent.toFixed(1)}</td>
                  <td>{m.ramMb.toFixed(1)}</td>
                  <td>{m.inferenceFps.toFixed(2)}</td>
                  <td>{m.latencyMs.toFixed(1)} ms</td>
                  <td>{m.droppedFrames}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        ) : <Empty>Chưa có lịch sử hiệu năng được lưu trong PostgreSQL.</Empty>}
      </section>
    </div>}
  </>
}