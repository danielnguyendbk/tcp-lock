import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'
import { CommandFeedback } from '../src/components/ui'
import type { Status } from '../src/types/access'

it('shows enrollment progress and only confirms linkage after EXECUTED', () => {
  const view = (status: Status) => renderToStaticMarkup(createElement(CommandFeedback, {
    enrollment: true,
    simulated: false,
    command: { id: 'enrollment-1', status, expiresAt: 0 },
  }))

  expect(view('PENDING')).toContain('Đang chờ thiết bị')
  expect(view('ACCEPTED')).toContain('Đang đăng ký vân tay')
  expect(view('ACCEPTED')).not.toContain('Đã liên kết')
  expect(view('EXECUTED')).toContain('Đã liên kết vân tay')
  expect(view('TIMEOUT')).toContain('chưa xác nhận kết quả')
  expect(view('FAILED')).toContain('Thao tác thất bại')
})
