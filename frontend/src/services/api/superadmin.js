import axios from 'axios'
import { env } from '../../config/env'

// Purely ephemeral, in-memory temporary session token.
// NEVER stored in localStorage, sessionStorage, cookies, IndexedDB, or cache.
let sessionToken = null

const BASE_URL = import.meta.env.DEV ? '' : env.apiBaseUrl

export function setSuperAdminToken(token) {
  sessionToken = token || null
}

export function clearSuperAdminToken() {
  sessionToken = null
}

export function hasSuperAdminToken() {
  return Boolean(sessionToken)
}

// Completely independent Axios client:
// - Uses `X-SuperAdmin-Token` header held strictly in React/JS memory
// - Zero cookies (`withCredentials: false`)
// - Zero Firebase Authorization Bearer tokens
export const superAdminApi = axios.create({
  baseURL: BASE_URL,
  withCredentials: false,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 15000,
})

superAdminApi.interceptors.request.use((config) => {
  if (sessionToken) {
    config.headers['X-SuperAdmin-Token'] = sessionToken
  }
  return config
})

superAdminApi.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      clearSuperAdminToken()
    }
    const detail = error.response?.data?.detail
    const message =
      (Array.isArray(detail)
        ? detail.map((item) => item.msg).join(' ')
        : detail) ||
      error.response?.data?.message ||
      (error.response?.status >= 500
        ? 'We could not complete that request. Please try again.'
        : 'Could not reach TrustDesk. Check your connection.')
    return Promise.reject({
      status: error.response?.status ?? null,
      message,
      data: error.response?.data ?? null,
    })
  },
)

export function revokeSuperAdminKeepalive() {
  const token = sessionToken
  sessionToken = null
  if (!token) return
  try {
    fetch(`${BASE_URL}/api/superadmin/logout`, {
      method: 'POST',
      keepalive: true,
      headers: {
        'X-SuperAdmin-Token': token,
      },
    }).catch(() => {})
  } catch {
    // Best-effort revocation only
  }
}

export async function getSuperAdminStatus() {
  const { data } = await superAdminApi.get('/api/superadmin/status')
  return data
}

export async function setupSuperAdmin({ setup_key, password, confirm_password }) {
  const { data } = await superAdminApi.post('/api/superadmin/setup', {
    setup_key,
    password,
    confirm_password,
  })
  setSuperAdminToken(data.session_token)
  return data
}

export async function loginSuperAdmin(password) {
  const { data } = await superAdminApi.post('/api/superadmin/login', {
    password,
  })
  setSuperAdminToken(data.session_token)
  return data
}

export async function getSuperAdminSession() {
  const { data } = await superAdminApi.get('/api/superadmin/session')
  return data
}

export async function logoutSuperAdmin() {
  const token = sessionToken
  clearSuperAdminToken()
  if (!token) return
  try {
    await axios.post(
      `${BASE_URL}/api/superadmin/logout`,
      {},
      {
        withCredentials: false,
        headers: {
          'X-SuperAdmin-Token': token,
        },
        timeout: 8000,
      },
    )
  } catch {
    // Token already cleared locally
  }
}

export async function saFetchOverview() {
  const { data } = await superAdminApi.get('/api/admin/overview')
  return data
}

export async function saFetchRequests(statusFilter = '') {
  const params = statusFilter ? { status: statusFilter } : {}
  const { data } = await superAdminApi.get('/api/admin/organization-requests', {
    params,
  })
  return data
}

export async function saApproveRequest(requestId, reviewNotes = '') {
  const { data } = await superAdminApi.post(
    `/api/admin/organization-requests/${requestId}/approve`,
    { review_notes: reviewNotes || null },
  )
  return data
}

export async function saRejectRequest(requestId, reviewNotes = '') {
  const { data } = await superAdminApi.post(
    `/api/admin/organization-requests/${requestId}/reject`,
    { review_notes: reviewNotes || null },
  )
  return data
}

export async function saFetchOrganizations() {
  const { data } = await superAdminApi.get('/api/admin/organizations')
  return data
}

export async function saCreateOrganization(payload) {
  const { data } = await superAdminApi.post('/api/organizations', payload)
  return data
}

export async function saUpdateOrganizationStatus(organizationId, state) {
  const { data } = await superAdminApi.patch(
    `/api/admin/organizations/${organizationId}/status`,
    null,
    { params: { state } },
  )
  return data
}

export async function saVerifyOrganization(organizationId) {
  const { data } = await superAdminApi.post(
    `/api/admin/organizations/${organizationId}/verify`,
  )
  return data
}

export async function saFetchOrganizationMembers(organizationId) {
  const { data } = await superAdminApi.get(
    `/api/admin/organizations/${organizationId}/members`,
  )
  return data
}

export async function saAddOrganizationMember(organizationId, payload) {
  const { data } = await superAdminApi.post(
    `/api/admin/organizations/${organizationId}/members`,
    payload,
  )
  return data
}

export async function saUpdateMemberRole(organizationId, userId, role) {
  const { data } = await superAdminApi.patch(
    `/api/admin/organizations/${organizationId}/members/${userId}`,
    { role },
  )
  return data
}

export async function saRemoveMember(organizationId, userId) {
  await superAdminApi.delete(
    `/api/admin/organizations/${organizationId}/members/${userId}`,
  )
}

export async function saFetchUsers() {
  const { data } = await superAdminApi.get('/api/admin/users')
  return data
}

export async function saFetchActivity({ page = 1, security = false } = {}) {
  const { data } = await superAdminApi.get('/api/admin/activity', {
    params: { page, security },
  })
  return data
}

export async function saUpdateSettings(acceptRequests) {
  const { data } = await superAdminApi.patch('/api/admin/settings', null, {
    params: { accept_requests: acceptRequests },
  })
  return data
}
