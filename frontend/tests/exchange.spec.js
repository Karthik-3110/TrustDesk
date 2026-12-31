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
  await org
    .getByLabel('Switch organization')
    .selectOption({ label: 'Exchange QA' })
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
  await requirement.fill('Certificate')
  for (const ext of ['pdf', 'png', 'jpg', 'jpeg'])
    await expect(
      org.getByRole('checkbox', { name: ext.toUpperCase(), exact: true }),
    ).toBeChecked()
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
  const visitor = await browser.newPage()
  await visitor.goto('/explore/organizations/qa-exchange')
  await click(visitor, 'Ask AI')
  await expect(visitor.getByLabel(/Allow AI-generated/)).not.toBeChecked()
  await visitor
    .getByPlaceholder(/Ask a question/)
    .fill('What is the deadline for ' + title + '?')
  await click(visitor, 'Send')
  await expect(
    visitor.getByText('The deadline for ' + title + ' is', { exact: false }),
  ).toBeVisible()
  await expect(
    visitor.getByRole('link', { name: 'View request', exact: true }),
  ).toHaveAttribute('href', /\/apply\/\d+/)
  await click(visitor, 'Which documents are required?')
  await expect(
    visitor.getByText(/Updated application \(Required\)/),
  ).toBeVisible()
  await visitor.close()
  const member = await login('member')
  await member.getByText('Available Requests', { exact: true }).click()
  await member.getByLabel('Search', { exact: true }).fill(title)
  await member
    .locator('article')
    .filter({ hasText: title })
    .getByText('View Details')
    .click()
  await click(member, 'Start Application')
  const assistant = member
    .locator('summary')
    .filter({ hasText: 'Application assistant' })
  await assistant.click()
  await click(member, 'What is my application status?')
  await expect(member.getByText(/Application records/)).toBeVisible()
  await assistant.click()
  async function submit(label) {
    await member
      .locator('input[type=file]')
      .setInputFiles(
        path.join(
          process.env.TD_FIXTURES,
          label === 'Submit Application' ? 'policy.pdf' : 'internal.pdf',
        ),
      )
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
    await expect(
      member.getByText(
        'Ready for submission with manual document verification.',
      ),
    ).toBeVisible()
    await click(member, 'Review Application')
    await member.getByRole('checkbox').check()
    await click(member, 'Submit for manual review')
    await expect(
      member.getByText('Application submitted successfully.'),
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
  const reviewer = await login('reviewer')
  await reviewer.goto(org.url())
  await click(reviewer, 'Start review')
  const input = reviewer.getByLabel('Document feedback')
  await expect(
    reviewer.getByRole('button', { name: 'Add feedback' }),
  ).toBeDisabled()
  await input.fill('Check the name')
  await click(reviewer, 'Add feedback')
  await expect(reviewer.getByText('Feedback added successfully.')).toBeVisible()
  await expect(input).toHaveValue('')
  await member.reload()
  await expect(member.getByText('Check the name').first()).toBeVisible()
  await reviewer.reload()
  await expect(reviewer.getByText('Check the name').first()).toBeVisible()
  await input.fill('Upload an updated copy')
  await click(reviewer, 'Request replacement')
  await click(reviewer, 'Confirm replacement')
  await expect(
    reviewer.getByText('Upload an updated copy', { exact: true }).first(),
  ).toBeVisible()

  await expect(
    reviewer.getByText('correction requested', { exact: true }).first(),
  ).toBeVisible()
  await member.reload()
  await submit('Resubmit Documents')
  await reviewer.reload()
  await click(reviewer, 'Start review')
  let accepts = 0,
    navigations = 0
  reviewer.on('request', (r) => {
    if (r.method() === 'POST' && r.url().endsWith('/accept')) accepts++
  })
  reviewer.on('framenavigated', (f) => {
    if (f === reviewer.mainFrame()) navigations++
  })
  await expect(
    reviewer.getByRole('button', { name: 'Approve Submission' }),
  ).toBeDisabled()
  await reviewer.getByLabel('Internal notes').fill('Private review only')
  await click(reviewer, 'Accept document')
  await expect(
    reviewer.getByText('Document accepted successfully.'),
  ).toBeVisible()
  await expect(reviewer.getByLabel('Internal notes')).toHaveValue(
    'Private review only',
  )
  expect(accepts).toBe(1)
  expect(navigations).toBe(0)
  await reviewer.reload()
  await expect(
    reviewer.getByRole('button', { name: 'Reopen review' }),
  ).toBeVisible()
  await expect(
    reviewer.getByRole('button', { name: 'Accept document' }),
  ).toHaveCount(0)
  await click(reviewer, 'Approve Submission')
  await expect(
    reviewer.getByText('approved', { exact: true }).first(),
  ).toBeVisible()
  await member.reload()
  await expect(
    member.getByText('approved', { exact: true }).first(),
  ).toBeVisible()
  await member.close()
  await reviewer.close()
  await org.goto('/organization')
  await org.getByLabel('Search scans').fill('policy.pdf')
  await org.getByRole('button', { name: 'Report', exact: true }).first().click()
  await expect(org.getByText('Copy fingerprint')).toBeVisible()
  await org.close()
})
