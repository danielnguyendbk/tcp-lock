import { randomUUID } from 'node:crypto'
import { expect, test } from '@playwright/test'

test('Chrome làm việc qua FastAPI và PostgreSQL, duy trì phiên rồi đăng xuất', async ({ page }) => {
  const username = process.env.TCP_LOCK_ADMIN_USERNAME
  const password = process.env.TCP_LOCK_ADMIN_PASSWORD
  if (!username || !password) throw new Error('Set the test database admin credentials first.')
  const code = 'UI-' + randomUUID().slice(0, 8).toUpperCase()
  const name = 'Kiểm chứng ' + code

  await page.goto('/users')
  await expect(page).toHaveURL(/\/login$/)
  await page.getByLabel('Tên đăng nhập').fill(username)
  await page.getByLabel('Mật khẩu').fill(password)
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
  await expect(page).toHaveURL(/\/users$/)
  await expect(page.getByText('Kết nối API')).toBeVisible()
  await expect(page.getByText('Bộ mô phỏng', { exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: 'Thêm người dùng' }).click()
  await page.getByLabel('Mã người dùng').fill(code)
  await page.getByLabel('Họ tên').fill(name)
  await page.getByRole('button', { name: 'Lưu', exact: true }).click()
  await expect(page.getByText(name, { exact: true })).toBeVisible()
  await page.reload()
  await expect(page.getByText(name, { exact: true })).toBeVisible()
  await page.getByRole('link', { name: 'Phân quyền', exact: true }).click()
  await expect(page).toHaveURL(/\/permissions$/)
  await page.getByRole('combobox', { name: 'Người dùng', exact: true }).selectOption({ label: name })
  await page.getByRole('button', { name: 'Lưu', exact: true }).click()
  await expect(page.getByRole('listitem').filter({ hasText: name }).getByText('Cho phép', { exact: true })).toBeVisible()
  await page.getByRole('link', { name: 'Lịch truy cập', exact: true }).click()
  await expect(page).toHaveURL(/\/schedules$/)
  await page.getByRole('combobox', { name: 'Người dùng', exact: true }).selectOption({ label: name })
  await page.getByLabel('T2', { exact: true }).check()
  await page.getByLabel('Bắt đầu').fill('08:00')
  await page.getByLabel('Kết thúc').fill('12:00')
  await page.getByRole('button', { name: 'Lưu', exact: true }).click()
  await expect(page.getByRole('listitem').filter({ hasText: name }).getByText('T2 · 08:00–12:00')).toBeVisible()
  await page.getByRole('link', { name: 'Mã PIN', exact: true }).click()
  await expect(page).toHaveURL(/\/pins$/)
  await page.getByRole('combobox', { name: 'Người dùng', exact: true }).selectOption({ label: name })
  await page.getByLabel('Mã PIN (4–8 chữ số)').fill('246810')
  await page.getByRole('button', { name: 'Lưu mã PIN', exact: true }).click()
  await expect(page.getByRole('listitem').filter({ hasText: name })).toBeVisible()
  expect(await page.evaluate(() => document.body.innerText)).not.toContain('246810')
  await page.getByRole('listitem').filter({ hasText: name }).getByRole('button', { name: 'Gỡ', exact: true }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Gỡ mã PIN', exact: true }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)

  await page.getByRole('link', { name: 'Kiểm toán', exact: true }).click()
  await expect(page.getByText('PIN_REMOVED', { exact: true }).first()).toBeVisible()
  await expect(page.getByText('PIN_SET', { exact: true }).first()).toBeVisible()
  await expect(page.getByText('SCHEDULE_CREATED', { exact: true }).first()).toBeVisible()
  await expect(page.getByText(new RegExp('DOOR-001/' + code + '/'))).toBeVisible()
  await page.getByRole('link', { name: 'Nhật ký', exact: true }).click()
  await page.getByRole('searchbox', { name: 'Người thực hiện' }).fill('missing-' + code)
  await expect(page.getByText('Không có sự kiện phù hợp.')).toBeVisible()
  await page.getByRole('link', { name: 'Tổng quan', exact: true }).click()
  await expect(page.getByText('Chưa nhận telemetry')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Mở khóa từ xa' })).toBeDisabled()

  await page.getByRole('link', { name: 'Tài khoản', exact: true }).click()
  await page.getByRole('button', { name: 'Đăng xuất' }).click()
  await expect(page).toHaveURL(/\/login$/)
  expect((await page.request.get('/api/auth/me')).status()).toBe(401)
})

test('Chrome confirms and persists security mode on the API database', async ({ page }) => {
  const username = process.env.TCP_LOCK_ADMIN_USERNAME
  const password = process.env.TCP_LOCK_ADMIN_PASSWORD
  if (!username || !password) throw new Error('Set the test database admin credentials first.')

  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/security')
  await page.locator('[name=username]').fill(username)
  await page.locator('[name=password]').fill(password)
  await page.locator('.login form button').click()
  await expect(page).toHaveURL(/\/security$/)
  const state = await (await page.request.get('/api/snapshot')).json()
  const path = '/api/doors/' + state.door.id + '/security'
  const initial = { mode: state.door.mode, dual: state.door.dual }
  try {
    const mode = page.locator('[name=mode]')
    await mode.selectOption('LOCKDOWN')
    await page.locator('form button.primary').click()
    await expect(page.getByRole('dialog')).toBeVisible()
    await page.getByRole('dialog').locator('button.danger').click()
    await expect(page.getByRole('dialog')).toHaveCount(0)
    await expect(page.getByText('LOCKDOWN', { exact: true })).toBeVisible()
    await page.reload()
    await expect(page.getByText('LOCKDOWN', { exact: true })).toBeVisible()

    const saved = await (await page.request.get('/api/snapshot')).json()
    expect(saved.door.mode).toBe('LOCKDOWN')
    expect(saved.door.lastSeen).toBeNull()
    expect(saved.audit.some((item: { action: string }) => item.action === 'SECURITY_POLICY_CHANGED')).toBe(true)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
  } finally {
    const response = await page.request.put(path, { data: initial, headers: { 'X-TCP-Lock-Request': 'web' } })
    expect(response.status()).toBe(204)
  }
})

test('Chrome thao tác AI Edge thực tế: đăng ký khuôn mặt 1:1 và video inference qua FastAPI/PostgreSQL', async ({ page }) => {
  const username = process.env.TCP_LOCK_ADMIN_USERNAME
  const password = process.env.TCP_LOCK_ADMIN_PASSWORD
  if (!username || !password) throw new Error('Set the test database admin credentials first.')

  await page.goto('/ai')
  await page.locator('[name=username]').fill(username)
  await page.locator('[name=password]').fill(password)
  await page.locator('.login form button').click()
  await expect(page).toHaveURL(/\/ai$/)
  await expect(page.getByRole('heading', { name: 'Giám sát AI Edge' })).toBeVisible()

  const snap = await (await page.request.get('/api/snapshot')).json()
  const activeUser = snap.people.find((p: { active: boolean }) => p.active)
  expect(activeUser).toBeTruthy()

  try {
    await page.getByRole('tab', { name: 'Khuôn mặt (1:1)' }).click()
    await page.getByRole('button', { name: 'Đăng ký khuôn mặt' }).click()
    await expect(page.getByText('Đăng ký: COMPLETED')).toBeVisible()
    await page.getByRole('button', { name: 'Kiểm tra 1:1' }).click()
    await expect(page.getByText('Đối chiếu 1:1: KHỚP')).toBeVisible()

    await page.getByRole('tab', { name: 'Điều khiển mô phỏng' }).click()
    await page.locator('[name=aiEnabled]').selectOption('true')
    await page.locator('[name=sourceMode]').selectOption('video_file')
    await page.getByRole('button', { name: 'Lưu cấu hình AI' }).click()
    await expect(page.getByText('Đã cập nhật cấu hình AI vào PostgreSQL.')).toBeVisible()

    await page.getByRole('tab', { name: 'Giám sát Camera' }).click()
    await expect(page.getByText('Video Simulation')).toBeVisible()
    await expect(page.locator('.ai-preview-box img')).toBeVisible({ timeout: 8000 })
  } finally {
    await page.request.put('/api/ai/config', {
      data: { aiEnabled: false, faceVerificationMode: 'FINGERPRINT_ONLY' },
      headers: { 'X-TCP-Lock-Request': 'web' },
    })
    if (activeUser) {
      await page.request.delete(`/api/ai/face/${activeUser.id}`, {
        headers: { 'X-TCP-Lock-Request': 'web' },
      })
    }
  }
})
