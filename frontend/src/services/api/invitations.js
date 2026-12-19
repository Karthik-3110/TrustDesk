import apiClient from './axios'

export async function createInvitationApi(organizationId, payload) {
  const response = await apiClient.post(
    `/api/organizations/${organizationId}/invitations`,
    payload
  )
  return response.data
}

export async function fetchOrganizationInvitations(organizationId) {
  const response = await apiClient.get(
    `/api/organizations/${organizationId}/invitations`
  )
  return response.data
}

export async function revokeInvitationApi(organizationId, invitationId) {
  const response = await apiClient.delete(
    `/api/organizations/${organizationId}/invitations/${invitationId}`
  )
  return response.data
}

export async function fetchMyInvitations() {
  const response = await apiClient.get('/api/me/invitations')
  return response.data
}

export async function acceptMyInvitationApi(invitationId) {
  const response = await apiClient.post(
    `/api/me/invitations/${invitationId}/accept`
  )
  return response.data
}

export async function rejectMyInvitationApi(invitationId) {
  const response = await apiClient.post(
    `/api/me/invitations/${invitationId}/reject`
  )
  return response.data
}
