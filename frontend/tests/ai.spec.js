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
  await expect(page.getByText(/couldn't find that information/)).toBeVisible({
    timeout: 60000,
  })
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth - innerWidth,
    ),
  ).toBeLessThanOrEqual(0)
  await page.getByRole('button', { name: 'New chat' }).click()
  await expect(page.getByText(/couldn't find that information/)).toHaveCount(0)
})
test('Workspace AI history and knowledge controls', async ({ page }) => {
  await page.goto('/login')
  await page.locator('#login-email').fill('admin@example.test')
  await page.locator('#login-password').fill(process.env.TD_TEST_PASSWORD)
  await page.getByRole('button', { name: 'Sign In', exact: true }).click()
  await expect(page).toHaveURL(/personal$/)
  await page
    .getByLabel('Switch workspace')
    .selectOption({ label: 'Library QA' })
  await expect(
    page.getByRole('link', { name: 'AI Assistant', exact: true }),
  ).toHaveCount(0)
  await page.getByRole('link', { name: 'Documents', exact: true }).click()
  await page.getByRole('link', { name: 'Manage Knowledge Base' }).click()
  await expect(page.getByText(/Last successful index/)).toBeVisible()
  await page.goto('/explore/organizations/qa-library')
  await page.getByRole('button', { name: 'Ask AI', exact: true }).click()
  await page
    .getByPlaceholder(/Ask a question/)
    .fill('Find the shuttle schedule')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Regenerate' })).toBeVisible({
    timeout: 60000,
  })
  await page.getByRole('button', { name: 'Helpful', exact: true }).click()
  await expect(page.getByText('Feedback saved')).toBeVisible()
  await page.getByRole('button', { name: 'History', exact: true }).click()
  await expect(
    page.getByRole('button', { name: 'Find the shuttle schedule' }),
  ).toBeVisible()
})

test('Keyboard, cancellation and profile isolation', async ({ page }) => {
  await page.setViewportSize({ width: 768, height: 960 })
  async function open(slug) {
    await page.goto('/explore/organizations/' + slug)
    await page.getByRole('button', { name: 'Ask AI', exact: true }).click()
  }
  await open('qa-library')
  const input = page.getByPlaceholder(/Ask a question/)
  await input.fill('What does this company do?')
  await input.press('Shift+Enter')
  await expect(input).toHaveValue(/do\?\n$/)
  const start = Date.now()
  const received = page.waitForResponse('**/api/ai/stream')
  await input.press('Enter')
  const response = await received
  await response.finished()
  const completed = Date.now()
  await expect(
    page.locator('article strong').filter({ hasText: 'Library QA' }),
  ).toBeVisible()
  console.log(
    'Profile submit to visible (ms)',
    Date.now() - start,
    'post-response (ms)',
    Date.now() - completed,
  )
  await page.route('**/api/ai/stream', async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 1500))
    await route.abort().catch(() => {})
  })
  await input.fill('Read the latest policy')
  await input.press('Enter')
  await page.getByRole('button', { name: 'Stop', exact: true }).click()
  await expect(input).toHaveValue('Read the latest policy')
  await expect(
    page.locator('article strong').filter({ hasText: 'Library QA' }),
  ).toBeVisible()
  await open('qa-exchange')
  await expect(input).toHaveValue('')
  await expect(
    page.locator('article strong').filter({ hasText: 'Library QA' }),
  ).toHaveCount(0)
  await expect(
    page.getByRole('heading', { name: 'Ask Exchange QA' }),
  ).toBeVisible()
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth - innerWidth,
    ),
  ).toBeLessThanOrEqual(0)
})

test('A citation loads the authorized page only on demand', async ({
  page,
  request,
}) => {
  const search = await request.get('/api/public/search?q=North%20internship')
  const doc = (await search.json()).documents.find(
    (d) => d.title === 'North internship',
  )
  expect(doc).toBeTruthy()
  let previews = 0
  page.on('request', (r) => {
    if (r.url().includes('/api/ai/sources/')) previews++
  })
  await page.setViewportSize({ width: 320, height: 780 })
  await page.goto('/explore/organizations/' + doc.organization_slug)
  await page.getByRole('button', { name: 'Ask AI', exact: true }).click()
  const input = page.getByPlaceholder(/Ask a question/)
  await input.fill('What is the minimum CGPA for the North internship?')
  await input.press('Enter')
  const citation = page.getByRole('button', { name: '[1]', exact: true })
  await expect(citation).toBeVisible({ timeout: 60000 })
  await expect(page.locator('article')).toContainText('7.5')
  await expect(page.locator('article')).not.toContainText('South internship')
  expect(previews).toBe(0)
  await citation.click()
  await expect(page.getByRole('dialog')).toContainText(
    'Selection includes an interview.',
  )
  expect(previews).toBe(1)
  await page.getByRole('button', { name: 'Close', exact: true }).click()
  await page.getByText('Sources (1)').click()
  await expect(
    page.getByRole('link', { name: 'Open document', exact: true }),
  ).toHaveAttribute('href', '/explore/documents/' + doc.document_id)
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth - innerWidth,
    ),
  ).toBeLessThanOrEqual(0)
})
