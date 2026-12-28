import apiClient from './axios'

export async function submitOrganizationRequest(payload) {
  const response = await apiClient.post('/api/organization-requests', payload)
  return response.data
}

export async function fetchMyOrganizationRequests() {
  const response = await apiClient.get('/api/organization-requests/my')
  return response.data
}

export async function fetchMyOrganizationRequest(requestId) {
  const response = await apiClient.get(
    `/api/organization-requests/${requestId}`,
  )
  return response.data
}

export async function adminFetchRequests(statusFilter = '') {
  const params = statusFilter ? { status: statusFilter } : {}
  const response = await apiClient.get('/api/admin/organization-requests', {
    params,
  })
  return response.data
}

export async function adminApproveRequest(requestId, reviewNotes = '') {
  const response = await apiClient.post(
    `/api/admin/organization-requests/${requestId}/approve`,
    { review_notes: reviewNotes || null },
  )
  return response.data
}

export async function adminRejectRequest(requestId, reviewNotes = '') {
  const response = await apiClient.post(
    `/api/admin/organization-requests/${requestId}/reject`,
    { review_notes: reviewNotes || null },
  )
  return response.data
}

export async function adminFetchOrganizations() {
  const response = await apiClient.get('/api/admin/organizations')
  return response.data
}

export async function adminFetchOrganizationMembers(organizationId, signal) {
  const response = await apiClient.get(
    `/api/admin/organizations/${organizationId}/members`,
    { signal },
  )
  return response.data
}

export async function adminFetchUsers() {
  const response = await apiClient.get('/api/admin/users')
  return response.data
}

export async function adminAddOrganizationMember(organizationId, payload) {
  const response = await apiClient.post(
    `/api/admin/organizations/${organizationId}/members`,
    payload,
  )
  return response.data
}

export async function adminUpdateMemberRole(organizationId, userId, role) {
  const response = await apiClient.patch(
    `/api/admin/organizations/${organizationId}/members/${userId}`,
    { role },
  )
  return response.data
}

export async function adminRemoveMember(organizationId, userId) {
  await apiClient.delete(
    `/api/admin/organizations/${organizationId}/members/${userId}`,
  )
}
