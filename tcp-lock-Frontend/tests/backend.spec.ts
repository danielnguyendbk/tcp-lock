import { randomUUID } from 'node:crypto'
import { readFile, rename, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import { expect, test, type Page } from '@playwright/test'

async function login(page: Page, path: string) {
  await page.goto(path)
  await expect(page).toHaveURL(/\/login$/)
  await page.getByLabel('Tên đăng nhập').fill(process.env.TCP_LOCK_ADMIN_USERNAME!)
  await page.getByLabel('Mật khẩu', { exact: true }).fill(process.env.TCP_LOCK_ADMIN_PASSWORD!)
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
  await expect(page).toHaveURL(new RegExp(path + '$'))
}

test('web tạo user, liên kết và xóa vân tay sau khi thiết bị xác nhận', async ({ page }) => {
  const name = 'Kiểm tra ' + randomUUID().slice(0, 8)
  await login(page, '/users')
  await page.getByRole('button', { name: 'Thêm người dùng' }).click()
  await page.getByLabel('Họ tên').fill(name)
  await page.getByRole('button', { name: 'Lưu', exact: true }).click()
  await expect(page.getByText(name, { exact: true })).toBeVisible()
  await page.getByRole('link', { name: 'Vân tay', exact: true }).click()
  await page.getByLabel('Người dùng').selectOption({ label: name })
  const slot = 77
  await page.getByLabel('ID vân tay').fill(String(slot))
  await page.getByRole('button', { name: 'Bắt đầu đăng ký' }).click()
  await expect(page.getByRole('listitem').filter({ hasText: name })).toBeVisible()
  await page.getByRole('button', { name: 'Xóa ID ' + slot }).click()
  await page.getByRole('button', { name: 'Gửi yêu cầu xóa' }).click()
  await expect(page.getByRole('listitem').filter({ hasText: name })).toHaveCount(0)
  await page.getByRole('link', { name: 'Kiểm toán', exact: true }).click()
  await expect(page.getByText('DELETE_PRINT', { exact: true }).first()).toBeVisible()
  await page.getByRole('link', { name: 'Tài khoản', exact: true }).click()
  await page.getByRole('button', { name: 'Đăng xuất' }).click()
  await expect(page).toHaveURL(/\/login$/)
})

test('web chỉ hiển thị mode đã được thiết bị lưu', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, '/security')
  await page.getByRole('combobox', { name: 'Chế độ', exact: true }).selectOption('LOCKDOWN')
  await page.locator('section').filter({ has: page.getByRole('heading', { name: 'Cập nhật chính sách' }) }).getByRole('button', {name:'Lưu',exact:true}).click()
  await page.getByRole('button', { name: 'Bật phong tỏa' }).click()
  await expect(page.getByText('LOCKDOWN', { exact: true })).toBeVisible()
  await page.reload()
  await expect(page.getByText('LOCKDOWN', { exact: true })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
})

test('web HTTPS đổi PIN qua kênh thiết bị đã ghép nối', async ({ page, baseURL }) => {
  test.skip(!baseURL?.startsWith('https:'), 'Ca đổi PIN yêu cầu HTTPS và broker TLS.')
  await login(page, '/pins')
  const pin = String(10000000 + crypto.getRandomValues(new Uint32Array(1))[0] % 90000000)
  const before = await (await page.request.get('/api/snapshot')).json()
  await page.getByLabel('Mật khẩu tài khoản web').fill('incorrect-regression-password')
  await page.getByLabel('PIN mới (6–8 chữ số)').fill(pin)
  await page.getByLabel('Nhập lại PIN mới').fill(pin)
  const rejected = page.waitForResponse(response => response.url().endsWith('/commands/local') && response.request().method() === 'POST')
  await page.getByRole('button', { name: 'Gửi yêu cầu đổi PIN' }).click()
  expect((await rejected).status()).toBe(403)
  await expect(page.getByText('Mật khẩu xác thực lại không đúng. Thay đổi chưa được gửi.', { exact: true })).toBeVisible()
  await expect(page).toHaveURL(/\/pins$/)
  expect((await page.request.get('/api/auth/me')).status()).toBe(200)
  const unchanged = await (await page.request.get('/api/snapshot')).json()
  expect(unchanged.door.policyVersion).toBe(before.door.policyVersion)
  expect(unchanged.change?.id).toBe(before.change?.id)
  await page.getByLabel('Mật khẩu tài khoản web').fill(process.env.TCP_LOCK_ADMIN_PASSWORD!)
  const sent = page.waitForResponse(response => response.url().endsWith('/commands/local') && response.request().method() === 'POST')
  await page.getByRole('button', { name: 'Gửi yêu cầu đổi PIN' }).click()
  expect((await sent).status()).toBe(202)
  await expect(page.getByText('Khóa đã áp dụng thay đổi', { exact: true })).toBeVisible()
})

test('audit lưu và hiển thị trước/sau khi bật rồi tắt Dual', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, '/security')
  const initial = await (await page.request.get('/api/snapshot')).json()
  const form = page.locator('section').filter({ has: page.getByRole('heading', { name: 'Cập nhật chính sách' }) })
  const dual = form.getByLabel('Yêu cầu hai người xác nhận', { exact: true })
  async function submitSecurity() {
    const response = page.waitForResponse(r => r.url().endsWith('/commands/local') && r.request().method() === 'POST')
    await form.getByRole('button', { name: 'Lưu', exact: true }).click()
    const accepted = await response
    expect(accepted.status()).toBe(202)
    const commandId = (await accepted.json()).id
    await expect.poll(async () => {
      const snapshot = await (await page.request.get('/api/snapshot')).json()
      return snapshot.change?.id === commandId ? snapshot.change.status : null
    }).toBe('EXECUTED')
    return commandId as string
  }
  await expect(form.getByRole('button', { name: 'Lưu', exact: true })).toBeEnabled()
  await dual.setChecked(!initial.door.dual)
  const commandId = await submitSecurity()
  await expect(dual).toBeChecked({ checked: !initial.door.dual })
  await expect(page.getByText('Khóa đã áp dụng thay đổi', { exact: true })).toBeVisible()
  await expect.poll(async () => {
    const snapshot = await (await page.request.get('/api/snapshot')).json()
    return snapshot.audit.find((a: { action: string; details?: { command_id?: string } }) => a.action === 'SECURITY' && a.details?.command_id === commandId)?.details
  }).toMatchObject({ old: { mode: initial.door.mode, dual: initial.door.dual }, new: { mode: initial.door.mode, dual: !initial.door.dual } })
  await page.goto('/audit')
  const row = page.getByRole('listitem').filter({ has: page.getByText('SECURITY', { exact: true }) }).filter({ hasText: 'WEB_ADMIN' }).first()
  await row.getByText('Giá trị trước và sau thay đổi').click()
  await expect(row).toContainText(initial.door.dual ? 'Yêu cầu hai người xác nhận: Bật → Tắt' : 'Yêu cầu hai người xác nhận: Tắt → Bật')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
  if (process.env.TCP_LOCK_BROWSER_ARTIFACT_DIR) await page.screenshot({ path: join(process.env.TCP_LOCK_BROWSER_ARTIFACT_DIR, 'dual-audit.png'), fullPage: true })
  await page.goto('/security')
  await expect(form.getByRole('button', { name: 'Lưu', exact: true })).toBeEnabled()
  await dual.setChecked(initial.door.dual)
  await submitSecurity()
  await expect(dual).toBeChecked({ checked: initial.door.dual })
  await expect(page.getByText('Khóa đã áp dụng thay đổi', { exact: true })).toBeVisible()
})

test('timeout giữ cấu hình xác nhận và phân biệt bản chỉnh sửa, không replay lệnh', async ({ page }) => {
  const control = process.env.TCP_LOCK_SIM_CONTROL_DIR
  test.skip(!control, 'Chạy qua test-web-local.py để điều khiển Python Simulator thật.')
  async function ignoreCommands(ignore: boolean) {
    const id = randomUUID()
    const pending = join(control!, id + '.tmp')
    await writeFile(pending, JSON.stringify({ id, ignore }))
    await rename(pending, join(control!, 'request.json'))
    await expect.poll(async () => {
      try { return JSON.parse(await readFile(join(control!, 'response.json'), 'utf8')).id }
      catch { return null }
    }).toBe(id)
  }
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, '/settings')
  const confirmed = page.getByRole('region', { name: 'Cấu hình đã xác nhận' })
  const before = await (await page.request.get('/api/snapshot')).json()
  const original = before.operating.settings.relock_if_not_open_seconds
  const draft = original === 10 ? 5 : 10
  await expect(page.getByRole('button', { name: 'Lưu cấu hình' })).toBeEnabled()
  await ignoreCommands(true)
  try {
    await page.getByLabel('Tự khóa nếu cửa chưa mở (giây)').fill(String(draft))
    await page.getByRole('button', { name: 'Lưu cấu hình' }).click()
    await expect(page.getByText('Đang chờ khóa xác nhận', { exact: true })).toBeVisible()
    await expect(confirmed.locator('div').filter({ has: page.locator('dt', { hasText: 'Tự khóa nếu cửa chưa mở' }) })).toContainText(original + ' giây')
    await expect(page.getByText('Chưa xác nhận được kết quả', { exact: false })).toBeVisible({ timeout: 10000 })
    await expect(page.getByRole('heading', { name: 'Bản chỉnh sửa' })).toBeVisible()
    await expect(page.getByLabel('Tự khóa nếu cửa chưa mở (giây)')).toHaveValue(String(draft))
    const timeout = await (await page.request.get('/api/snapshot')).json()
    expect(timeout.door.policyVersion).toBe(before.door.policyVersion)
    expect(timeout.operating.settings.relock_if_not_open_seconds).toBe(original)
    if (process.env.TCP_LOCK_BROWSER_ARTIFACT_DIR) await page.screenshot({ path: join(process.env.TCP_LOCK_BROWSER_ARTIFACT_DIR, 'timeout-confirmed-and-draft.png'), fullPage: true })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
  } finally {
    await ignoreCommands(false)
  }
  await page.reload()
  await expect(page.getByRole('region', { name: 'Cấu hình đã xác nhận' })).toBeVisible()
  await expect(page.getByLabel('Tự khóa nếu cửa chưa mở (giây)')).toHaveValue(String(original))
  const after = await (await page.request.get('/api/snapshot')).json()
  expect(after.door.policyVersion).toBe(before.door.policyVersion)
  expect(after.operating.settings.relock_if_not_open_seconds).toBe(original)
})
