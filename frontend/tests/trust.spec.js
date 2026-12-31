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
