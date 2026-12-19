import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { AlertCircle, X } from 'lucide-react'
import type { Command } from '../types/access'

export const reasonText: Record<string, string> = {
  ACCESS_GRANTED: 'Truy cập hợp lệ',
  UNKNOWN_FINGERPRINT: 'Vân tay chưa đăng ký',
  USER_DISABLED: 'Người dùng đã bị vô hiệu hóa',
  NO_PERMISSION: 'Không có quyền vào cửa',
  OUTSIDE_SCHEDULE: 'Ngoài lịch truy cập',
  TEMP_ACCESS_EXPIRED: 'Quyền tạm thời đã hết hạn',
  SECOND_APPROVER_REQUIRED: 'Cần người thứ hai xác nhận',
  DUAL_APPROVAL_TIMEOUT: 'Hết thời gian chờ người thứ hai',
  DUAL_POLICY_CHANGED: 'Quyền hoặc chính sách đã thay đổi trong khi chờ',
  INVALID_PIN: 'PIN mở cửa không đúng',
  DUAL_FINGERPRINT_REQUIRED: 'Cần hai người xác nhận bằng vân tay',
  LOCAL_DATA_ERROR: 'Dữ liệu tại khóa chưa sẵn sàng',
  REVISION_CONFLICT: 'Dữ liệu tại khóa đã thay đổi. Hãy tải lại.',
  DEVICE_LOCKOUT: 'Thiết bị đang trong thời gian chờ bảo mật',
  DEVICE_DISABLED: 'Cửa hoặc thiết bị đã bị vô hiệu hóa',
  LOCKDOWN_ACTIVE: 'Cửa đang ở chế độ phong tỏa',
  DEVICE_OFFLINE: 'Thiết bị ngoại tuyến',
  DEVICE_ERROR: 'Thiết bị báo lỗi',
  POLICY_BLOCKED: 'Chính sách trên thiết bị chặn lệnh',
  POLICY_NOT_READY: 'Thiết bị chưa xác nhận chính sách',
  ENROLL_FAILED: 'Thiết bị báo đăng ký vân tay thất bại',
  ENROLLMENT_TIMEOUT: 'Hết thời gian hoàn tất đăng ký',
  ENROLLMENT_INTERRUPTED: 'Đăng ký bị gián đoạn',
  FINGERPRINT_CANCELLED: 'Đã hủy trên bàn phím',
  DELETE_PRINT_FAILED: 'Chưa xác nhận xóa mẫu trên thiết bị',
  SLOT_BINDING_CHANGED: 'Liên kết vân tay đã thay đổi',
  SLOT_RECONCILIATION_REQUIRED: 'Cần đối soát slot trên cảm biến trước khi đăng ký',
  SLOT_OCCUPIED: 'Cảm biến báo slot đã có mẫu vân tay',
  SLOT_UNVERIFIED: 'Thiết bị chưa xác minh được slot còn trống',
  SENSOR_UNAVAILABLE: 'Thiết bị không giao tiếp được với cảm biến vân tay',
  SAMPLES_MISMATCH: 'Hai lần quét không khớp hoặc chất lượng mẫu không đủ',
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
  DOOR_LEFT_OPEN: 'Cảm biến báo cửa mở quá lâu',
  RISK_MEDIUM: 'Chuỗi sự kiện đạt ngưỡng rủi ro trung bình',
  RISK_HIGH: 'Chuỗi sự kiện đạt ngưỡng rủi ro cao',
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

export function CommandFeedback({ command, enrollment = false, deletion = false, simulated = true }: { command?: Command | null; enrollment?: boolean; deletion?: boolean; simulated?: boolean }) {
  const text = command && {
    PENDING: enrollment ? (simulated ? 'Đang chờ thiết bị mô phỏng xác nhận vân tay…' : 'Đang chờ thiết bị xác nhận vân tay…') : simulated ? 'Đang chờ ACK mô phỏng…' : 'Đang chờ ACK thiết bị…',
    ACCEPTED: deletion ? 'Đang xóa mẫu trên cảm biến…' : !enrollment ? 'Thiết bị đang xử lý lệnh…' : simulated ? 'Thiết bị mô phỏng đang đăng ký vân tay…' : 'Đang đăng ký vân tay. Làm theo hướng dẫn trên thiết bị.',
    EXECUTED: deletion ? 'Đã xóa vân tay' : enrollment ? (simulated ? 'Đã liên kết vân tay mô phỏng' : 'Đã liên kết vân tay') : simulated ? 'Đã nhận ACK thực thi mô phỏng' : 'Đã nhận ACK thực thi từ thiết bị',
    FAILED: 'Thao tác thất bại',
    TIMEOUT: 'Hết thời gian chờ, chưa xác nhận kết quả',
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
    if (busy || disabled) return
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
