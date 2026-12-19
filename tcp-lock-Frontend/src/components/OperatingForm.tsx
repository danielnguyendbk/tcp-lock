import { Form, Notice } from './ui'
import { defaultOperating, type AccessService, type AuditSettings, type OperatingSettings, type Snapshot } from '../types/access'

export function OperatingForm({ data, service, online }: { data: Snapshot; service: AccessService; online: boolean }) {
  const config = data.operating
  const value = config?.settings ?? defaultOperating
  return <section className="panel padded"><h2>Cấu hình vận hành cửa</h2>
    {config?.applied ? <div role="region" aria-label="Cấu hình đã xác nhận">
      <Notice>Thiết bị đã áp dụng cấu hình {config.revision}</Notice>
      <dl className="confirmed-settings">
        <div><dt>Cảnh báo cửa mở liên tục</dt><dd>{value.door_open_alarm_seconds / 60} phút</dd></div>
        <div><dt>Khóa tạm sau số lần không nhận diện</dt><dd>{value.failed_scan_lockout_threshold == null ? 'Tắt' : value.failed_scan_lockout_threshold + ' lần'}</dd></div>
        <div><dt>Thời gian khóa tạm</dt><dd>{value.failed_scan_cooldown_seconds} giây</dd></div>
        <div><dt>Tự khóa nếu cửa chưa mở</dt><dd>{value.relock_if_not_open_seconds} giây</dd></div>
        <div><dt>Chờ người xác nhận thứ hai</dt><dd>{value.dual_approval_window_seconds} giây</dd></div>
      </dl>
      {!online && <p>Dữ liệu từ lần xác nhận gần nhất; khóa đang mất kết nối.</p>}
    </div> : <Notice>Đang chờ thiết bị xác nhận cấu hình.</Notice>}
    <h3>Bản chỉnh sửa</h3>
    <p>Các ô bên dưới là bản chỉnh sửa, chỉ có hiệu lực sau khi khóa xác nhận. Khi chưa có kết quả, cấu hình đã xác nhận ở trên vẫn được giữ nguyên.</p>
    <Form disabled={!online} key={config?.revision} label="Lưu cấu hình" submit={async values => {
      const n = (key: string) => Number(values.get(key))
      await service.saveOperating({
        door_open_alarm_seconds: n('alarm') * 60,
        failed_scan_lockout_threshold: values.get('threshold') === 'off' ? null : n('threshold') as OperatingSettings['failed_scan_lockout_threshold'],
        failed_scan_cooldown_seconds: n('cooldown'),
        relock_if_not_open_seconds: n('relock'),
        dual_approval_window_seconds: n('dualWindow'),
      })
    }}>
      <label>Cảnh báo cửa mở liên tục (phút)<input name="alarm" type="number" min={5} max={60} step={1} defaultValue={value.door_open_alarm_seconds / 60} required /></label>
      <label>Khóa tạm sau số lần không nhận diện<select name="threshold" defaultValue={value.failed_scan_lockout_threshold ?? 'off'}>{[5, 10, 15, 20].map(n => <option key={n} value={n}>{n} lần liên tiếp</option>)}<option value="off">Không khóa tạm</option></select></label>
      <p>Dù tắt khóa tạm, lần sai thứ 5 vẫn cảnh báo; hệ thống tiếp tục ghi lịch sử và đánh giá rủi ro.</p>
      <label>Thời gian khóa tạm (giây)<input name="cooldown" type="number" min={15} max={300} step={15} defaultValue={value.failed_scan_cooldown_seconds} required /></label>
      <label>Tự khóa nếu cửa chưa mở (giây)<input name="relock" type="number" min={5} max={15} step={1} defaultValue={value.relock_if_not_open_seconds} required /></label>
      <label>Chờ người xác nhận thứ hai (giây)<input name="dualWindow" type="number" min={30} max={60} step={5} defaultValue={value.dual_approval_window_seconds} required /></label>
      <p>Cấu hình theo cửa. Phiên mở cửa, khóa tạm và xác nhận đang diễn ra giữ thời gian lúc bắt đầu; ngưỡng báo cửa mở mới áp dụng từ lần mở tiếp theo.</p>
    </Form></section>
}


export function OperatingAudit({ details }: { details?: { old?: AuditSettings; new?: AuditSettings } | null }) {
  const previous = details?.old
  const next = details?.new
  if (!previous || !next) return null
  if ('mode' in previous && 'mode' in next) {
    const modes = { NORMAL: 'Bình thường', ELEVATED: 'Tăng cường', LOCKDOWN: 'Phong tỏa' }
    return <details className="audit-changes"><summary>Giá trị trước và sau thay đổi</summary><ul>
      {previous.mode !== next.mode && <li>Chế độ: {modes[previous.mode]} → {modes[next.mode]}</li>}
      {previous.dual !== next.dual && <li>Yêu cầu hai người xác nhận: {previous.dual ? 'Bật' : 'Tắt'} → {next.dual ? 'Bật' : 'Tắt'}</li>}
    </ul></details>
  }
  if ('mode' in previous || 'mode' in next) return null
  const labels: Record<keyof OperatingSettings, string> = {
    door_open_alarm_seconds: 'Báo cửa mở (giây)', failed_scan_lockout_threshold: 'Số lần trước khóa tạm',
    failed_scan_cooldown_seconds: 'Khóa tạm (giây)', relock_if_not_open_seconds: 'Tự khóa cửa chưa mở (giây)',
    dual_approval_window_seconds: 'Chờ xác nhận (giây)',
  }
  return <details className="audit-changes"><summary>Giá trị trước và sau thay đổi</summary><ul>{(Object.keys(labels) as (keyof OperatingSettings)[]).filter(k => previous[k] !== next[k]).map(k => <li key={k}>{labels[k]}: {previous[k] ?? 'Tắt'} → {next[k] ?? 'Tắt'}</li>)}</ul></details>
}
