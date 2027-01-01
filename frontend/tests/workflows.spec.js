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
  await page.goto('/login')
  await page.locator('#login-email').fill(role + '@example.test')
  await page.locator('#login-password').fill(password)
  await button(page, 'Sign In').click()
  await expect(page).toHaveURL(/personal$/)
  if (role === 'admin')
    await page
      .getByLabel('Switch workspace')
      .selectOption({ label: 'Library QA' })
}

test.skip(
  process.env.APP_ENV !== 'test' ||
    !password ||
    process.env.FIREBASE_AUTH_EMULATOR_HOST !== '127.0.0.1:19099',
  'Requires local Firebase fixtures',
)
let failures, rejectedUploads
test.beforeEach(async ({ page }) => {
  failures = []
  rejectedUploads = null
  page.on('dialog', (dialog) => dialog.accept())
  page.on('pageerror', (error) => failures.push(error.message))
  page.on('response', (res) => {
    if (
      rejectedUploads &&
      res.status() === 415 &&
      res.url().endsWith('/documents/upload')
    ) {
      rejectedUploads.push(res.status())
      return
    }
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
    if (
      rejectedUploads &&
      msg.text().includes('415 (Unsupported Media Type)') &&
      msg.location().url.endsWith('/documents/upload')
    )
      return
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
  await expect(page.getByText('Library assistant')).toHaveCount(0)
  await page.goto('/assistant')
  await expect(page).toHaveURL(/\/explore$/)
  await expect(
    page.getByRole('heading', { name: 'Explore organizations' }),
  ).toBeVisible()
  await page.goto('/organization/assistant')
  await expect(page).toHaveURL(/\/explore$/)
  await expect(
    page.getByRole('heading', { name: 'Explore organizations' }),
  ).toBeVisible()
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
  await expect(page.locator('#sa-password')).toBeVisible()
  await responsive(page, 'login')
})

test('ordinary membership does not grant platform access', async ({ page }) => {
  await login(page, 'member')
  await page.goto('/super-admin/dashboard')
  await expect(page.locator('#sa-password')).toBeVisible()
  await expect(page.getByText('Platform Overview')).toHaveCount(0)
  await page.goto('/requests/new')
  await expect(page.getByLabel(/display name/i)).toBeVisible()
  await responsive(page, 'request')
})

test('switch, invite, upload, preview, publish and revoke', async ({
  page,
}) => {
  await login(page, 'admin')
  await page.getByRole('link', { name: 'Team', exact: true }).click()
  await button(page, 'Invite member').click()
  await page
    .getByPlaceholder('registered.user@organization.com')
    .fill('member@example.test')
  await button(page, 'Send Invitation').click()
  await expect(page.getByText(/In-app invitation sent/)).toBeVisible()
  await responsive(page, 'members')
  await page.getByRole('link', { name: 'Documents', exact: true }).click()
  await button(page, 'Upload document').click()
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
  await expect(
    page.getByText(/Published successfully 1 · Internal 1/),
  ).toBeVisible({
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
  await button(page, 'Account menu').click()
  await button(page, 'Sign out').click()
  await expect(
    page.getByRole('link', { name: 'Sign in', exact: true }),
  ).toBeVisible()
  await page.waitForURL(/\/(?:login)?$/)
  await login(page, 'member')
  await page.goto('/explore')
  await page.getByLabel('Search library').fill('Exchange QA')
  await page.getByText('Exchange QA', { exact: true }).click()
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
    page.getByRole('heading', { name: 'Direct uploads' }),
  ).toBeVisible()
  await responsive(page, 'submissions')
})

test('retry, duplicate detection and queued cancellation', async ({ page }) => {
  await login(page, 'admin')
  await page.getByRole('link', { name: 'Documents', exact: true }).click()
  await button(page, 'Upload document').click()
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
  rejectedUploads = []
  await input.setInputFiles({
    name: 'corrupt.pdf',
    mimeType: 'application/pdf',
    buffer: Buffer.from('%PDF-1.4-corrupted'),
  })
  await button(page, 'Upload 1 file').click()
  await button(page, 'Retry').click()
  await expect(
    page.getByText('Internal 2 \u00b7 Request failed 1'),
  ).toBeVisible()
  await expect(page.getByText(/Invalid or damaged document/)).toBeVisible()
  expect(rejectedUploads).toEqual([415, 415])
  await button(page, 'Hide queue').click()
  await button(page, 'Security review').click()
  await expect(
    page.getByRole('heading', { name: 'No documents here yet' }),
  ).toBeVisible()
  await expect(page.locator('.doc-grid:not(.list-head)')).toHaveCount(0)
  await page.getByRole('link', { name: 'Settings' }).click()
  await expect(page.getByText('Public address')).toBeVisible()
  await responsive(page, 'settings')
  await page.getByLabel('Industry').fill('Higher education')
  await button(page, 'Save settings').click()
  await expect(page.getByText('Settings saved.')).toBeVisible()
  await page.reload()
  await expect(page.getByLabel('Industry')).toHaveValue('Higher education')
})

test('workspace URLs, permissions, keyboard menus and mobile drawer', async ({
  page,
}) => {
  await login(page, 'admin')
  const picker = page.getByLabel('Switch workspace')
  const links = page.locator('#workspace-menu a')
  await expect(links).toHaveText([
    'Dashboard',
    'Documents',
    'Requests',
    'Submissions',
    'Team',
    'Settings',
  ])
  await expect(page.locator('h1')).toHaveText('Library QA')
  const library = page.url()
  await picker.selectOption({ label: 'Exchange QA' })
  await expect(page.locator('h1')).toHaveText('Exchange QA')
  await page.reload()
  await expect(page.locator('h1')).toHaveText('Exchange QA')
  await page.goBack()
  await expect(page).toHaveURL(library)
  await expect(page.locator('h1')).toHaveText('Library QA')
  await button(page, 'Collapse sidebar').click()
  await button(page, 'Expand sidebar').click()
  await page.goto('/organization/members')
  await expect(page.locator('h1')).toHaveText('Team')
  await page.getByRole('link', { name: 'Pending invitations' }).click()
  await expect(page).toHaveURL(/team\/invitations\?org=/)
  await page.goto('/organization/documents?org=unauthorized')
  await expect(page.locator('h1')).toHaveText('Access restricted')
  await page.goto('/requests')
  await expect(page).toHaveURL(/personal#applications$/)
  await expect(
    page.getByRole('heading', { name: 'Organization applications' }),
  ).toBeVisible()
  await page.goto('/invited')
  await expect(links).toHaveText([
    'Overview',
    'Explore',
    'Requests',
    'My Submissions',
  ])
  await expect(
    page.getByRole('link', { name: 'Invited', exact: true }),
  ).toHaveAttribute('aria-current', 'page')
  await button(page, 'Account menu').press('Enter')
  await expect(page.getByRole('link', { name: 'Profile' })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(button(page, 'Sign out')).toBeHidden()
  await page.getByRole('button', { name: /^Notifications/ }).click()
  await page.getByRole('link', { name: 'View all notifications' }).click()
  await expect(page.locator('h1')).toHaveText('Notifications')
  await page
    .locator('main')
    .getByRole('button', { name: 'Mark all as read' })
    .click()
  await expect(
    page.getByRole('button', { name: 'Notifications', exact: true }),
  ).toBeVisible()
  await page.setViewportSize({ width: 375, height: 740 })
  await button(page, 'Navigation').click()
  await expect(picker).toBeFocused()
  await picker.selectOption({ label: 'Library QA' })
  await expect(picker).toBeHidden()
  await expect(page.locator('h1')).toHaveText('Library QA')
  await responsive(page, 'dashboard')
  await button(page, 'Account menu').click()
  await button(page, 'Sign out').click()
  await page.waitForURL(/\/login$/)
  await page.goto(library)
  await page.locator('#login-email').fill('admin@example.test')
  await page.locator('#login-password').fill(password)
  await button(page, 'Sign In').click()
  await expect(page).toHaveURL(library)
  await expect(page.locator('h1')).toHaveText('Library QA')
})

test('reviewers see document review tools without management controls', async ({
  page,
}) => {
  await login(page, 'reviewer')
  await page
    .getByLabel('Switch workspace')
    .selectOption({ label: 'Exchange QA' })
  await expect(page.locator('#workspace-menu a')).toHaveText([
    'Dashboard',
    'Documents',
    'Submissions',
  ])
  await page.goto('/organization/knowledge')
  await expect(page.locator('h1')).toHaveText('Access restricted')
  await page.goto('/organization/settings')
  await expect(page.locator('h1')).toHaveText('Access restricted')
})
