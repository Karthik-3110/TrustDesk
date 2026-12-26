import apiClient from './axios'

export async function uploadDocumentForScan(
  organizationId,
  file,
  options = {}
) {
  const formData = new FormData()
  formData.append('file', file)
  if (options.intended_visibility) {
    formData.append('intended_visibility', options.intended_visibility)
  }
  if (options.public_title) {
    formData.append('public_title', options.public_title)
  }
  if (options.public_description) {
    formData.append('public_description', options.public_description)
  }
  if (options.category_id) {
    formData.append('category_id', options.category_id)
  }
  if (options.tags) {
    formData.append('tags', options.tags)
  }
  formData.append(
    'allow_public_download',
    options.allow_public_download ? 'true' : 'false'
  )
  formData.append(
    'require_visitor_login',
    options.require_visitor_login ? 'true' : 'false'
  )
  const response = await apiClient.post(
    `/api/organizations/${organizationId}/documents/upload`,
    formData,
    {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      timeout: 60000,
    }
  )
  return response.data
}

export async function fetchOrganizationDocuments(organizationId) {
  const response = await apiClient.get(
    `/api/organizations/${organizationId}/documents`
  )
  return response.data
}

export async function fetchOrganizationDocumentDetail(
  organizationId,
  documentId
) {
  const response = await apiClient.get(
    `/api/organizations/${organizationId}/documents/${documentId}`
  )
  return response.data
}

export async function fetchDocumentCategories(organizationId) {
  const response = await apiClient.get(
    `/api/organizations/${organizationId}/documents/categories`
  )
  return response.data
}

export async function createDocumentCategory(organizationId, payload) {
  const response = await apiClient.post(
    `/api/organizations/${organizationId}/documents/categories`,
    payload
  )
  return response.data
}

export async function publishDocument(organizationId, documentId, payload) {
  const response = await apiClient.post(
    `/api/organizations/${organizationId}/documents/${documentId}/publish`,
    payload
  )
  return response.data
}

export async function markDocumentInternal(organizationId, documentId) {
  const response = await apiClient.post(
    `/api/organizations/${organizationId}/documents/${documentId}/internal`
  )
  return response.data
}

export async function unpublishDocument(organizationId, documentId) {
  const response = await apiClient.post(
    `/api/organizations/${organizationId}/documents/${documentId}/unpublish`
  )
  return response.data
}

export async function updateDocumentMetadata(
  organizationId,
  documentId,
  payload
) {
  const response = await apiClient.patch(
    `/api/organizations/${organizationId}/documents/${documentId}/metadata`,
    payload
  )
  return response.data
}

export async function deleteOrganizationDocument(organizationId, documentId) {
  await apiClient.delete(
    `/api/organizations/${organizationId}/documents/${documentId}`
  )
}

export async function fetchDocumentVersions(organizationId, documentId) {
  const response = await apiClient.get(
    `/api/organizations/${organizationId}/documents/${documentId}/versions`
  )
  return response.data
}

export async function uploadDocumentVersion(
  organizationId,
  documentId,
  file,
  changeNotes
) {
  const formData = new FormData()
  formData.append('file', file)
  if (changeNotes) {
    formData.append('change_notes', changeNotes)
  }
  const response = await apiClient.post(
    `/api/organizations/${organizationId}/documents/${documentId}/versions`,
    formData,
    {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      timeout: 60000,
    }
  )
  return response.data
}

export async function approveDocumentVersion(
  organizationId,
  documentId,
  versionId
) {
  const response = await apiClient.post(
    `/api/organizations/${organizationId}/documents/${documentId}/versions/${versionId}/approve`
  )
  return response.data
}

export async function fetchPublicProfileSettings(organizationId) {
  const response = await apiClient.get(
    `/api/organizations/${organizationId}/public-profile`
  )
  return response.data
}

export async function updatePublicProfileSettings(organizationId, payload) {
  const response = await apiClient.patch(
    `/api/organizations/${organizationId}/public-profile`,
    payload
  )
  return response.data
}
