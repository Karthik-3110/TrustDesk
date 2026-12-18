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
  const response = await apiClient.post(
    `/api/organizations/${organizationId}/invitations/${invitationId}/revoke`
  )
  return response.data
}

export async function validateInvitationApi(token) {
  const response = await apiClient.get(`/api/invitations/${token}`)
  return response.data
}

export async function acceptInvitationApi(token) {
  const response = await apiClient.post(`/api/invitations/${token}/accept`)
  return response.data
}
