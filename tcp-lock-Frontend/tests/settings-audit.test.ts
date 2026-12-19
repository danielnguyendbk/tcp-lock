import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'
import { OperatingAudit } from '../src/components/OperatingForm'
import { defaultOperating } from '../src/types/access'

it('shows both mode and Dual changes from a security audit', () => {
  const view = renderToStaticMarkup(createElement(OperatingAudit, { details: {
    old: { mode: 'NORMAL', dual: false }, new: { mode: 'LOCKDOWN', dual: true },
  } }))
  expect(view).toContain('Chế độ: Bình thường → Phong tỏa')
  expect(view).toContain('Yêu cầu hai người xác nhận: Tắt → Bật')
})

it('still displays operating audits written before security audit support', () => {
  const view = renderToStaticMarkup(createElement(OperatingAudit, { details: {
    old: defaultOperating, new: { ...defaultOperating, relock_if_not_open_seconds: 10 },
  } }))
  expect(view).toContain('Tự khóa cửa chưa mở (giây): 5 → 10')
})

it('keeps old audit entries without inventing before/after values', () => {
  expect(renderToStaticMarkup(createElement(OperatingAudit, { details: {} }))).toBe('')
})
