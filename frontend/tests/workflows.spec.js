import { test, expect } from '@playwright/test'
import { join } from 'node:path'

const password = process.env.TD_TEST_PASSWORD
const unique = Date.now()
const widths = [320, 375, 390, 430, 768, 1024, 1280, 1440, 1920]
async function responsive(page, view) {
  for (const width of widths) {
    await page.setViewportSize({ width, height: 840 })
    await page.evaluate(
      () => new Promise((resolve) => requestAnimationFrame(() => resolve())),
    )
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - innerWidth,
    )
    expect(overflow, view + ' ' + width).toBeLessThanOrEqual(0)
    if ([375, 1280].includes(width))
      await page.screenshot({
        path: join(process.env.TD_FIXTURES, view + width + '.png'),
      })
  }
  await page.setViewportSize({ width: 1280, height: 850 })
}
const button = (page, name) => page.getByRole('button', { name, exact: true })
async function login(page, role) {
  await page.goto(role === 'admin' ? '/super-admin/login' : '/login')
  await page.locator('#login-email').fill(role + '@example.test')
  await page.locator('#login-password').fill(password)
  await button(page, 'Sign In').click()
  await expect(page).toHaveURL(
    role === 'admin' ? /super-admin\/dashboard/ : /organization$/,
  )
}
let failures
test.beforeEach(async ({ page }) => {
  failures = []
  page.on('dialog', (dialog) => dialog.accept())
  page.on('pageerror', (error) => failures.push(error.message))
  page.on('response', (res) => {
    if (
      res.status() >= 400 &&
      !(res.url().endsWith('/api/auth/me') && res.status() === 404)
    )
      failures.push(res.status() + ' ' + new URL(res.url()).pathname)
  })
  page.on('requestfailed', (req) => {
    if (!req.failure()?.errorText.includes('ABORTED'))
      failures.push('Network ' + new URL(req.url()).pathname)
  })
  page.on('console', (msg) => {
    if (msg.type() === 'error' && !msg.text().includes('404'))
      failures.push(msg.text().slice(0, 120))
  })
})
test.afterEach(() => expect(failures).toEqual([]))

test('public directory, registration, reset and mobile sign-in', async ({
  page,
}) => {
  await page.goto('/')
  await expect(page.locator('.directory')).toBeVisible()
  await responsive(page, 'directory')
  await page.setViewportSize({ width: 375, height: 800 })
  await button(page, 'Navigation').click()
  await page.getByRole('link', { name: 'Library assistant' }).click()
  await expect(
    page.getByRole('heading', { name: 'Library assistant' }),
  ).toBeVisible()
  await responsive(page, 'assistant')
  await page.goto('/register')
  await page.locator('#register-name').fill('Test reader')
  await page
    .locator('#register-email')
    .fill('reader' + unique + '@example.test')
  await page.locator('#register-password').fill(password)
  await page.locator('#register-confirm-password').fill(password)
  await responsive(page, 'register')
  await button(page, 'Create Account').click()
  await expect(
    page.getByText('Verify your email', { exact: true }),
  ).toBeVisible()
  await page.goto('/forgot-password')
  await page.locator('#reset-email').fill('member@example.test')
  await button(page, 'Send Reset Link').click()
  await expect(
    page.getByText(/password reset link has been sent/),
  ).toBeVisible()
  await page.goto('/super-admin/dashboard')
  await expect(page.locator('#login-email')).toBeVisible()
  await responsive(page, 'login')
})

test('member requests organization, admin approves and manages workspace', async ({
  page,
}) => {
  await login(page, 'member')
  await page.goto('/super-admin/dashboard')
  await expect(page.getByText('Access restricted')).toBeVisible()
  await page.goto('/requests/new')
  const org = 'Access ' + unique
  await page.locator('#req-org-name').fill(org)
  await page
    .locator('#req-official-email')
    .fill('office' + unique + '@example.test')
  await page.locator('#req-designation').fill('Manager')
  await page.locator('#req-purpose').fill('Employee handbook publishing')
  await responsive(page, 'request')
  await button(page, 'Submit Request').click()
  await expect(page).toHaveURL(/requests\/[a-f0-9-]+$/)
  await button(page, 'Sign out').click()
  await expect(page.locator('#login-email')).toBeVisible()
  await login(page, 'admin')
  await expect(page.getByText('Platform overview')).toBeVisible()
  await responsive(page, 'admin')
  await button(page, 'Approvals').click()
  await expect(page.getByText(org).first()).toBeVisible()
  await responsive(page, 'approvals')
  await button(page, 'Approve & Provision').click()
  await expect(
    page.getByText('Approved ' + org, { exact: false }),
  ).toBeVisible()
  await button(page, 'Organizations & members').click()
  await expect(button(page, 'Suspend organization')).toBeVisible()
  await responsive(page, 'adminOrgs')
})

test('create, switch, invite, upload, preview, publish and revoke', async ({
  page,
}) => {
  await login(page, 'admin')
  for (const label of ['First', 'Second']) {
    await page.goto('/super-admin/organizations/new')
    await page.locator('#org-name').fill(label + ' ' + unique)
    await button(page, 'Create Organization').click()
    await expect(page).toHaveURL(/organization$/)
  }
  await page
    .getByLabel('Switch organization')
    .selectOption({ label: 'First ' + unique })
  await page.getByRole('link', { name: 'Members', exact: true }).click()
  await page
    .getByPlaceholder('registered.user@organization.com')
    .fill('member@example.test')
  await button(page, 'Send Invitation').click()
  await expect(page.getByText(/In-app invitation sent/)).toBeVisible()
  await responsive(page, 'members')
  await page.getByRole('link', { name: 'Documents', exact: true }).click()
  await button(page, 'Upload files').click()
  const files = page.getByLabel('Choose files')
  await files.setInputFiles(
    ['policy', 'internal', 'cancel'].map((n) =>
      join(process.env.TD_FIXTURES, n + '.pdf'),
    ),
  )
  await button(page, 'Remove').last().click()
  await page.getByLabel('Visibility').first().selectOption('public')
  await page.getByLabel('Public title').fill('Policy ' + unique)
  await page.getByLabel('Description').fill('Annual leave policy')
  await page.getByLabel('Allow downloads').check()
  await responsive(page, 'queue')
  await button(page, 'Upload 2 files').click()
  await expect(page.getByText(/Published 1 · Internal 1/)).toBeVisible({
    timeout: 60000,
  })
  await button(page, 'Hide queue').click()
  await responsive(page, 'documents')
  await button(page, 'Published').click()
  await page.getByLabel('Search documents').fill('Policy ' + unique)
  await button(page, 'View').click()
  await responsive(page, 'report')
  await button(page, 'Preview & download').click()
  await expect(page.getByText('Download file')).toBeVisible()
  await button(page, 'Close').click()
  await page.goto('/explore')
  await page.getByLabel('Search library').fill('Policy ' + unique)
  await page.getByText('Policy ' + unique, { exact: true }).click()
  await expect(page.getByText(/Employees receive twenty/)).toBeVisible()
  await responsive(page, 'reader')
  await page.goto('/organization/documents')
  await button(page, 'Published').click()
  await button(page, 'View').click()
  await button(page, 'Unpublish').click()
  await expect(page.getByText('1 of 1 updated.')).toBeVisible()
  await button(page, 'Sign out').click()
  await expect(page.locator('#login-email')).toBeVisible()
  await login(page, 'member')
  await page.goto('/explore')
  await page.getByLabel('Search library').fill('Second ' + unique)
  await page.getByText('Second ' + unique, { exact: true }).click()
  await button(page, 'Submit files privately').click()
  await page
    .getByLabel('Choose files')
    .setInputFiles(join(process.env.TD_FIXTURES, 'policy.pdf'))
  await button(page, 'Upload 1 file').click()
  await expect(page.getByText('Submitted privately 1')).toBeVisible({
    timeout: 60000,
  })
  await responsive(page, 'portal')
  await page.goto('/invitations')
  await button(page, 'Accept Invitation').first().click()
  await expect(page.getByText(/Joined /)).toBeVisible()
  await page.goto('/profile')
  await expect(page.locator('h1')).toBeVisible()
  await responsive(page, 'profile')
  await page.goto('/outsider')
  await expect(
    page.getByText('My submissions', { exact: true }).last(),
  ).toBeVisible()
  await responsive(page, 'submissions')
})

test('retry, duplicate detection and queued cancellation', async ({ page }) => {
  await login(page, 'admin')
  await page.goto('/super-admin/organizations/new')
  await page.locator('#org-name').fill('Queue ' + unique)
  await button(page, 'Create Organization').click()
  await expect(page).toHaveURL(/organization$/)
  await page.getByRole('link', { name: 'Documents', exact: true }).click()
  await button(page, 'Upload files').click()
  const input = page.getByLabel('Choose files')
  const file = (name) => join(process.env.TD_FIXTURES, name + '.pdf')
  await input.setInputFiles(file('policy'))
  await input.setInputFiles(file('policy'))
  await expect(page.getByText(/already in the queue/)).toBeVisible()
  await input.setInputFiles([file('internal'), file('cancel')])
  let release
  const gate = new Promise((resolve) => {
    release = resolve
  })
  let requests = 0
  await page.route('**/documents/upload', async (route) => {
    requests++
    await gate
    await route.continue()
  })
  await button(page, 'Upload 3 files').click()
  await button(page, 'Cancel').click()
  release()
  await expect(page.getByText('Internal 2')).toBeVisible({ timeout: 60000 })
  expect(requests).toBe(2)
  await input.setInputFiles({
    name: 'corrupt.pdf',
    mimeType: 'application/pdf',
    buffer: Buffer.from('%PDF-1.4-corrupted'),
  })
  await button(page, 'Upload 1 file').click()
  await button(page, 'Retry').click()
  await expect(page.getByText('Internal 2 · Extraction failed 1')).toBeVisible()
  await button(page, 'Security review').click()
  await expect(page.locator('.doc-grid:not(.list-head)')).toHaveCount(1)
  await page.getByRole('link', { name: 'Public settings' }).click()
  await expect(page.getByText('Public address')).toBeVisible()
  await responsive(page, 'settings')
})
