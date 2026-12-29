import { test, expect } from '@playwright/test'
import path from 'node:path'

test('publish, submit, request a replacement, resubmit and approve', async ({
  browser,
}) => {
  test.skip(
    process.env.APP_ENV !== 'test' ||
      !process.env.TD_TEST_PASSWORD ||
      process.env.FIREBASE_AUTH_EMULATOR_HOST !== '127.0.0.1:19099',
  )
  const title = 'Placement ' + Date.now()
  async function login(role) {
    const p = await browser.newPage()
    p.on('dialog', (dialog) => dialog.accept())
    await p.goto('/login')
    await p.locator('#login-email').fill(role + '@example.test')
    await p.locator('#login-password').fill(process.env.TD_TEST_PASSWORD)
    await p.getByRole('button', { name: 'Sign In', exact: true }).click()
    await expect(p).toHaveURL(/personal$/)
    return p
  }
  const click = (page, name) =>
    page.getByRole('button', { name, exact: true }).click()
  const org = await login('admin')
  await org.getByText('Document Requests', { exact: true }).click()
  await org.getByText('Create Request', { exact: true }).click()
  await org.getByLabel('Request title').fill(title)
  await click(org, 'Save as Draft')
  await click(org, 'Edit request')
  await expect(org.getByLabel('Request title')).toHaveValue(title)
  await org
    .getByLabel('Description', { exact: true })
    .fill('Upload your application')
  await org.getByLabel('Category').selectOption('Recruitment')
  await org.getByLabel('Submission deadline').fill('2036-01-01T10:00')
  await click(org, 'Next')
  await click(org, 'Add Document Requirement')
  const expected = org.getByLabel('Expected document type')
  const requirement = org.getByLabel('Document name', { exact: true })
  await requirement.fill('resume upload pdf/ docs')
  await expect(expected).toHaveValue('RESUME')
  await requirement.fill('Resume or tax invoice')
  await expect(org.getByText(/Multiple document types found/)).toBeVisible()
  await expected.selectOption('ANY_TYPE')
  await requirement.fill('Latest CV')
  await expect(expected).toHaveValue('ANY_TYPE')
  await expected.selectOption('RESUME')
  await requirement.fill('Updated application')
  await expect(expected).toHaveValue('RESUME')
  await click(org, 'Save as Draft')
  await click(org, 'Edit request')
  await click(org, 'Next')
  await expect(expected).toHaveValue('RESUME')
  await click(org, 'Next')
  await org.getByLabel('Visibility').selectOption('PUBLIC')
  await click(org, 'Next')
  await click(org, 'Publish Request')
  await expect(org.getByText('Open public preview')).toBeVisible()
  const member = await login('member')
  await member.getByText('Available Requests', { exact: true }).click()
  await member.getByLabel('Search', { exact: true }).fill(title)
  await member
    .locator('article')
    .filter({ hasText: title })
    .getByText('View Details')
    .click()
  await click(member, 'Start Application')
  async function submit(label) {
    await member
      .locator('input[type=file]')
      .setInputFiles(path.join(process.env.TD_FIXTURES, 'policy.pdf'))
    if (label === 'Submit Application') {
      await click(member, 'Save Draft')
      await expect(member.getByText('Changes saved.')).toBeVisible()
      await member.reload()
      await click(member, 'Preview / download')
      await expect(member.locator('pre')).toContainText('Annual leave')
    }
    await expect(
      member.getByText('Expected document', { exact: true }).first(),
    ).toBeVisible()
    await click(member, 'Continue for manual review')
    await member.getByRole('checkbox').check()
    await click(member, label)
    await expect(
      member.getByText('Your documents have been submitted successfully.'),
    ).toBeVisible()
    await click(member, 'View Submission')
  }
  await submit('Submit Application')
  await org.getByText('View submissions', { exact: true }).click()
  await org.getByRole('link', { name: 'View', exact: true }).click()
  await org
    .getByText('Sentinel security report', { exact: true })
    .first()
    .click()
  await expect(org.getByText('Copy fingerprint')).toBeVisible()
  await click(org, 'Start review')
  await org.getByLabel('Document feedback').fill('Upload an updated copy')
  await click(org, 'Request replacement')
  await expect(
    org.getByText('Upload an updated copy', { exact: true }).first(),
  ).toBeVisible()
  await click(org, 'Request Corrections')
  await expect(
    org.getByText('correction requested', { exact: true }).first(),
  ).toBeVisible()
  await member.reload()
  await submit('Resubmit Documents')
  await org.reload()
  await click(org, 'Start review')
  await click(org, 'Accept remaining eligible documents and approve')
  await expect(org.getByText('approved', { exact: true }).first()).toBeVisible()
  await member.reload()
  await expect(
    member.getByText('approved', { exact: true }).first(),
  ).toBeVisible()
  await member.close()
  await org.goto('/organization')
  await org.getByLabel('Search scans').fill('policy.pdf')
  await org.getByRole('button', { name: 'Report', exact: true }).first().click()
  await expect(org.getByText('Copy fingerprint')).toBeVisible()
  await org.close()
})
