import { test, expect } from '@playwright/test'

test('independent admin session and mobile public directory', async ({
  page,
}) => {
  test.skip(
    process.env.APP_ENV !== 'test' || !process.env.TD_TEST_ADMIN_PASSWORD,
    'Requires isolated test administrator',
  )
  await page.goto('/superadmin')
  await page.locator('#sa-password').fill(process.env.TD_TEST_ADMIN_PASSWORD)
  await page.getByText('Unlock Dashboard').click()
  await expect(
    page.getByText('Platform Overview', { exact: true }),
  ).toBeVisible()
  await page.getByText('AI monitoring', { exact: true }).click()
  await expect(page.getByText('Recent routing decisions')).toBeVisible()
  await page.getByText('Document screening', { exact: true }).click()
  await expect(page.getByText('Sentinel services')).toBeVisible()
  await page.getByText('Applications & verification').click()
  await expect(page.getByText('Verification center')).toBeVisible()
  await page.getByText('Approved', { exact: true }).first().click()
  await expect(
    page.getByRole('heading', { name: 'Organization information' }),
  ).toBeVisible()
  await expect(
    page.getByRole('heading', { name: 'Applicant information' }),
  ).toBeVisible()
  await page.getByRole('button', { name: 'Reported organizations' }).click()
  await expect(
    page.getByRole('heading', { name: 'Reported organizations' }),
  ).toBeVisible()
  await page.reload()
  await expect(page.locator('#sa-password')).toBeVisible()
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/explore')
  await expect(
    page.getByRole('heading', { name: 'Explore organizations' }),
  ).toBeVisible()
})

test('personal dashboard saves and resumes a draft', async ({ page }) => {
  test.skip(
    process.env.APP_ENV !== 'test' ||
      process.env.FIREBASE_AUTH_EMULATOR_HOST !== '127.0.0.1:19099' ||
      !process.env.TD_TEST_PASSWORD,
    'Requires local Firebase fixtures',
  )
  await page.goto('/login')
  await page.locator('#login-email').fill('member@example.test')
  await page.locator('#login-password').fill(process.env.TD_TEST_PASSWORD)
  await page.getByRole('button', { name: 'Sign In', exact: true }).click()
  await expect(page).toHaveURL(/personal$/)
  await page.getByText('Apply for an organization').click()
  const name = 'Draft ' + Date.now()
  await page.getByLabel(/display name/i).fill(name)
  await page.getByRole('button', { name: 'Save draft' }).click()
  await expect(page).toHaveURL(/requests\/[a-f0-9-]+$/)
  await page.reload()
  await expect(page.getByLabel(/display name/i)).toHaveValue(name)
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.locator('#field-legal_name')).toBeFocused()
  await expect(
    page.getByText('Organization legal name is required.'),
  ).toBeVisible()
  for (const [field, value] of Object.entries({
    legal_name: name,
    industry: 'Education',
    country: 'IN',
    address: 'Office',
    description: 'Education and training',
    contact_email: 'test@example.org',
  })) {
    await page.locator('#field-' + field).fill(value)
  }
  await page.locator('#field-organization_type').selectOption('Startup')
  await page.getByRole('button', { name: 'Continue', exact: true }).click()
  await expect(
    page.getByRole('heading', { name: /Applicant and Email Verification/ }),
  ).toBeVisible()
  await expect(
    page.getByRole('button', { name: 'Send 4-digit code' }),
  ).toBeVisible()
})

test('registration pause reaches open forms and survives dashboard refresh', async ({
  page,
  context,
}) => {
  test.skip(
    process.env.APP_ENV !== 'test' ||
      process.env.FIREBASE_AUTH_EMULATOR_HOST !== '127.0.0.1:19099' ||
      !process.env.TD_TEST_ADMIN_PASSWORD ||
      !process.env.TD_TEST_PASSWORD,
  )
  const admin = await context.newPage()
  admin.on('dialog', (dialog) => dialog.accept())
  const checkbox = admin.getByLabel('Accept new organization requests')
  async function unlock() {
    await admin.locator('#sa-password').fill(process.env.TD_TEST_ADMIN_PASSWORD)
    await admin.getByText('Unlock Dashboard').click()
    await admin.getByRole('button', { name: 'Platform settings' }).click()
    await expect(checkbox).toBeVisible()
  }
  async function change(enabled) {
    const response = admin.waitForResponse(
      (r) =>
        r.request().method() === 'PATCH' &&
        new URL(r.url()).pathname === '/api/admin/settings',
    )
    await checkbox.click()
    const result = await response
    expect(new URL(result.url()).searchParams.get('accept_requests')).toBe(
      String(enabled),
    )
    expect(await result.json()).toEqual({ accept_requests: enabled })
    await expect(checkbox).toBeChecked({ checked: enabled })
    await expect(admin.getByText('Platform settings updated.')).toBeVisible()
  }
  await page.goto('/login')
  await page.locator('#login-email').fill('admin@example.test')
  await page.locator('#login-password').fill(process.env.TD_TEST_PASSWORD)
  await page.getByRole('button', { name: 'Sign In', exact: true }).click()
  await page.getByRole('link', { name: 'Apply for an organization' }).click()
  const title = 'Pause test ' + Date.now()
  const display = page.getByLabel(/display name/i)
  await display.fill(title)
  await page.getByRole('button', { name: 'Save draft' }).click()
  await expect(page).toHaveURL(/requests\/[a-f0-9-]+$/)
  const draft = page.url()
  await expect(display).toHaveValue(title)
  await admin.goto('/superadmin')
  await unlock()
  await expect(checkbox).toBeChecked()
  const paused = page.getByText(
    /Organization registrations are temporarily paused/,
  )
  try {
    await change(false)
    await expect(paused).toBeVisible({ timeout: 5000 })
    await expect(display).toHaveCount(0)
    await expect(page.getByText(title, { exact: true })).toBeVisible()
    await admin.reload()
    await unlock()
    await expect(checkbox).not.toBeChecked()
    await page.goto('/requests/new')
    await expect(paused).toBeVisible()
    await expect(display).toHaveCount(0)
    await page.getByRole('link', { name: 'Back to dashboard' }).click()
    await expect(
      page.getByRole('button', { name: 'Apply for an organization' }),
    ).toBeDisabled()
    await page
      .getByLabel('Switch workspace')
      .selectOption({ label: 'Library QA' })
    await expect(page.locator('h1')).toHaveText('Library QA')
    await expect(
      page.getByRole('button', {
        name: 'Apply for verification or update identity',
      }),
    ).toBeDisabled()
    await page.getByRole('link', { name: 'Create request' }).click()
    await expect(page.getByLabel('Request title')).toBeVisible()
    await page.goto(draft)
    await expect(paused).toBeVisible()
  } finally {
    if (!(await checkbox.isChecked())) await change(true)
  }
  await expect(display).toHaveValue(title)
  await page.goto('/requests/new')
  await expect(display).toBeVisible()
})
