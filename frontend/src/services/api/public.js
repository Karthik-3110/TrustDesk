import apiClient from './axios'
import { env } from '../../config/env'

export async function fetchPublicOrganizations(params = {}) {
  const response = await apiClient.get('/api/public/organizations', { params })
  return response.data
}

export async function fetchPublicOrganizationProfile(slug) {
  const response = await apiClient.get(`/api/public/organizations/${slug}`)
  return response.data
}

export async function fetchPublicOrganizationDocuments(slug, params = {}) {
  const response = await apiClient.get(
    `/api/public/organizations/${slug}/documents`,
    { params }
  )
  return response.data
}

export async function globalPublicSearch(query, limit = 15) {
  const response = await apiClient.get('/api/public/search', {
    params: { q: query, limit },
  })
  return response.data
}

export async function fetchPublicDocumentReader(documentId) {
  const response = await apiClient.get(`/api/public/documents/${documentId}`)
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

export function getPublicPreviewUrl(documentId) {
  return `${env.apiBaseUrl}/api/public/documents/${documentId}/preview`
}

export function getPublicDownloadUrl(documentId) {
  return `${env.apiBaseUrl}/api/public/documents/${documentId}/download`
}
