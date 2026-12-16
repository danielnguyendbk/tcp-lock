import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { AlertCircle, X } from 'lucide-react'
import type { Command } from '../types/access'

export const reasonText: Record<string, string> = {
  ACCESS_GRANTED: 'Xác thực hợp lệ',
  UNKNOWN_FINGERPRINT: 'Vân tay chưa đăng ký',
  UNKNOWN_PIN: 'Mã PIN không đúng',
  USER_DISABLED: 'Người dùng đã bị vô hiệu hóa',
  NO_PERMISSION: 'Không có quyền vào cửa',
  OUTSIDE_SCHEDULE: 'Ngoài lịch truy cập',
  TEMP_ACCESS_EXPIRED: 'Quyền tạm thời đã hết hạn',
  SECOND_APPROVER_REQUIRED: 'Cần người thứ hai xác nhận',
  DUAL_APPROVAL_TIMEOUT: 'Hết thời gian chờ người thứ hai',
  DUAL_POLICY_CHANGED: 'Quyền hoặc chính sách đã thay đổi trong khi chờ',
  DEVICE_LOCKOUT: 'Thiết bị đang trong thời gian chờ bảo mật',
  DEVICE_DISABLED: 'Cửa hoặc thiết bị đã bị vô hiệu hóa',
  LOCKDOWN_ACTIVE: 'Cửa đang ở chế độ phong tỏa',
  DEVICE_OFFLINE: 'Thiết bị ngoại tuyến',
  DEVICE_ERROR: 'Thiết bị báo lỗi',
  POLICY_BLOCKED: 'Chính sách trên thiết bị chặn lệnh',
  POLICY_NOT_READY: 'Thiết bị chưa xác nhận chính sách',
  SENSOR_TIMEOUT: 'Cảm biến không phản hồi trong hạn',
  SENSOR_PACKET_ERROR: 'Gói tin của cảm biến không hợp lệ',
  SENSOR_OFFLINE: 'Chưa kết nối cảm biến vân tay',
  SENSOR_BUSY: 'Cảm biến đang bận',
  DUPLICATE_FINGER: 'Vân tay này đã có trong cảm biến',
  FINGER_MISMATCH: 'Hai lần quét không trùng khớp',
  ENROLL_TIMEOUT: 'Hết giờ thao tác trên cảm biến',
  ENROLL_FAILED: 'Thiết bị báo đăng ký vân tay thất bại',
  OFFLINE_POLICY_EXPIRED: 'Chính sách ngoại tuyến đã hết hạn',
  OFFLINE_POLICY_UNTRUSTED: 'Chữ ký chính sách ngoại tuyến không hợp lệ',
  OFFLINE_POLICY_MISSING: 'Thiếu chính sách ngoại tuyến',
  OFFLINE_POLICY_BLOCKED: 'Chính sách chặn truy cập ngoại tuyến',
  CLOCK_UNTRUSTED: 'Đồng hồ thiết bị chưa được xác minh',
  DEVICE_TIMEOUT: 'Thiết bị không nhận được quyết định trong hạn',
  ACK_TIMEOUT: 'Hết thời gian chờ phản hồi',
  INVALID_SLOT: 'ID vân tay không hợp lệ',
  DUPLICATE_SLOT: 'ID vân tay đã được liên kết trên thiết bị',
  MULTIPLE_FAILED_ATTEMPTS: 'Nhiều lần xác thực thất bại',
  DOOR_OPEN: 'Cửa đang mở',
  DOOR_OPEN_WHILE_LOCKED: 'Cửa mở khi chốt đang khóa',
  DOOR_LEFT_OPEN: 'Cảm biến báo cửa mở quá lâu',
  RISK_MEDIUM: 'Chuỗi sự kiện đạt ngưỡng rủi ro trung bình',
  RISK_HIGH: 'Chuỗi sự kiện đạt ngưỡng rủi ro cao',
  FACE_MATCHED: 'Khuôn mặt trùng khớp 1:1',
  FACE_MISMATCHED: 'Khuôn mặt không khớp mẫu đã đăng ký',
  FACE_NOT_ENROLLED: 'Người dùng chưa đăng ký khuôn mặt',
  NO_FACE: 'Không phát hiện khuôn mặt trong khung hình',
  MULTIPLE_FACES: 'Phát hiện nhiều hơn một khuôn mặt',
  LOW_QUALITY_FACE: 'Khuôn mặt quá nhỏ hoặc bị mờ',
  CAMERA_OFFLINE: 'Camera đang ngoại tuyến',
  AI_UNAVAILABLE: 'Dịch vụ AI chưa sẵn sàng (fail-closed)',
  LOITERING_SUSPECTED: 'Phát hiện người đứng lâu trước cửa',
  TAILGATING_SUSPECTED: 'Phát hiện đi theo (số người vào vượt ngưỡng)',
  DOOR_OPEN_ZERO_ENTRY: 'Cửa mở nhưng không ghi nhận người đi qua',
  PERSON_ENTERED: 'Phát hiện người đi qua vạch vào cửa',
  PERSON_EXITED: 'Phát hiện người đi ra ngoài',
}

export function Badge({ children, tone = 'neutral' }: { children: ReactNode; tone?: 'neutral' | 'good' | 'warn' | 'bad' | 'blue' }) {
  return <span className={'badge ' + tone}>{children}</span>
}

export function Heading({ title, description, action }: { title: string; description?: string; action?: ReactNode }) {
  return <div className="page-head"><div><h1>{title}</h1>{description && <p>{description}</p>}</div>{action}</div>
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="empty">{children}</p>
}

export function CommandFeedback({ command, enrollment = false, simulated = true }: { command?: Command | null; enrollment?: boolean; simulated?: boolean }) {
  const text = command && {
    PENDING: enrollment ? (simulated ? 'Đang chờ thiết bị mô phỏng xác nhận vân tay…' : 'Đang chờ thiết bị xác nhận vân tay…') : simulated ? 'Đang chờ ACK mô phỏng…' : 'Đang chờ ACK thiết bị…',
    EXECUTED: enrollment ? (simulated ? 'Đã liên kết vân tay mô phỏng' : 'Đã liên kết vân tay') : simulated ? 'Đã nhận ACK thực thi mô phỏng' : 'Đã nhận ACK thực thi từ thiết bị',
    FAILED: 'Thao tác thất bại',
    TIMEOUT: 'Lệnh đã hết hạn',
    DENIED: 'Yêu cầu bị từ chối',
  }[command.status]
  return <div role="status" className={command ? 'feedback ' + command.status.toLowerCase() : ''}>
    {text}{command?.reason && <small>{reasonText[command.reason] ?? command.reason} · {command.reason}</small>}
  </div>
}

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const element = dialog.current!
    const previous = document.activeElement
    element.showModal()
    return () => {
      element.close()
      if (previous instanceof HTMLElement) previous.focus()
    }
  }, [])
  return <dialog ref={dialog} aria-labelledby="modal-title" onCancel={event => { event.preventDefault(); onClose() }}>
    <div className="dialog-head"><h2 id="modal-title">{title}</h2><button type="button" className="icon-button" aria-label="Đóng hộp thoại" onClick={onClose}><X size={20} /></button></div>
    {children}
  </dialog>
}

export function Form({ submit, children, label = 'Lưu', disabled = false }: {
  submit: (data: FormData) => void | Promise<void>; children: ReactNode; label?: string; disabled?: boolean
}) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function handle(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    setError('')
    setBusy(true)
    try {
      await submit(new FormData(event.currentTarget))
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'Không thể lưu thay đổi.')
    } finally {
      setBusy(false)
    }
  }
  return <form className="form" onSubmit={handle} aria-busy={busy}>
    {children}
    <p className="form-error" role="alert">{error}</p>
    <button className="primary" disabled={disabled || busy}>{busy ? 'Đang xử lý…' : label}</button>
  </form>
}

export function Notice({ children }: { children: ReactNode }) {
  return <p className="notice"><AlertCircle size={18} aria-hidden />{children}</p>
}
