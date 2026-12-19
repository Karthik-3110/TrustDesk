import apiClient from './axios'

export async function uploadDocumentForScan(organizationId, file) {
  const formData = new FormData()
  formData.append('file', file)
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
