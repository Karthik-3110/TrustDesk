import { test, expect } from '@playwright/test'
test.skip(
  process.env.APP_ENV !== 'test' || !process.env.TD_TEST_PASSWORD,
  'Requires local test fixtures',
)
test('Ask AI streams an anonymous answer and clears it on mobile', async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 840 })
  await page.goto('/explore/organizations/qa-library')
  await page.getByRole('button', { name: 'Ask AI', exact: true }).click()
  await page
    .getByPlaceholder(/Ask a question/)
    .fill('What is the price of a tennis racket?')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.getByText(/couldn't find this information/)).toBeVisible({
    timeout: 60000,
  })
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth - innerWidth,
    ),
  ).toBeLessThanOrEqual(0)
  await page.getByRole('button', { name: 'New chat' }).click()
  await expect(page.getByText(/couldn't find this information/)).toHaveCount(0)
})
test('Workspace AI history and knowledge controls', async ({ page }) => {
  await page.goto('/login')
  await page.locator('#login-email').fill('admin@example.test')
  await page.locator('#login-password').fill(process.env.TD_TEST_PASSWORD)
  await page.getByRole('button', { name: 'Sign In', exact: true }).click()
  await expect(page).toHaveURL(/personal$/)
  await page
    .getByLabel('Switch organization')
    .selectOption({ label: 'Library QA' })
  await page.getByRole('link', { name: 'AI Assistant', exact: true }).click()
  await page
    .getByPlaceholder(/Ask a question/)
    .fill('Find the shuttle schedule')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Regenerate' })).toBeVisible({
    timeout: 60000,
  })
  await page.getByRole('button', { name: 'Helpful', exact: true }).click()
  await expect(page.getByText('Feedback saved')).toBeVisible()
  await page.getByRole('link', { name: 'Knowledge Base' }).click()
  await expect(page.getByText(/Last successful index/)).toBeVisible()
})
