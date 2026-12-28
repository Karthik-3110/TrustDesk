import apiClient from './axios'
export async function fetchPublicOrganizationProfile(slug, signal) {
  const response = await apiClient.get(`/api/public/organizations/${slug}`, {
    signal,
  })
  return response.data
}

export async function fetchPublicOrganizationDocuments(
  slug,
  params = {},
  signal,
) {
  const response = await apiClient.get(
    `/api/public/organizations/${slug}/documents`,
    { params, signal },
  )
  return response.data
}

export async function askPublicQuestion({
  question,
  organizationSlug = null,
  topK = 5,
}) {
  const response = await apiClient.post('/api/public/ask', {
    question,
    organization_slug: organizationSlug,
    top_k: topK,
  })
  return response.data
}
