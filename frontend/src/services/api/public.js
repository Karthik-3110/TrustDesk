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
