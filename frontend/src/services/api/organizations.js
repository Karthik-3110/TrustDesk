import apiClient from './axios'

export async function fetchOrganizations() {
  const response = await apiClient.get('/api/organizations')
  return response.data
}

export async function createOrganizationApi(payload) {
  const response = await apiClient.post('/api/organizations', payload)
  return response.data
}

export async function fetchOrganizationDetail(organizationId) {
  const response = await apiClient.get(`/api/organizations/${organizationId}`)
  return response.data
}

export async function updateOrganizationApi(organizationId, payload) {
  const response = await apiClient.patch(
    `/api/organizations/${organizationId}`,
    payload
  )
  return response.data
}

export async function fetchOrganizationMembers(organizationId) {
  const response = await apiClient.get(
    `/api/organizations/${organizationId}/members`
  )
  return response.data
}

export async function updateOrganizationMemberRoleApi(
  organizationId,
  userId,
  role
) {
  const response = await apiClient.patch(
    `/api/organizations/${organizationId}/members/${userId}/role`,
    { role }
  )
  return response.data
}

export async function removeOrganizationMemberApi(organizationId, userId) {
  await apiClient.delete(
    `/api/organizations/${organizationId}/members/${userId}`
  )
}
