import axios from 'axios'
import { env } from '../../config/env'
import { auth, getCurrentIdToken } from '../firebase/firebase'

const apiClient = axios.create({
  baseURL: env.apiBaseUrl,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 15000,
})

// Automatically attach the current Firebase ID token to outgoing API requests.
apiClient.interceptors.request.use(
  async (config) => {
    config.requestUid = auth?.currentUser?.uid
    if (!config.headers.Authorization && auth?.currentUser) {
      const token = await getCurrentIdToken(false)
      if (token) {
        config.headers.Authorization = `Bearer ${token}`
      }
    }
    return config
  },
  (error) => Promise.reject(error),
)

// Handle expired tokens once via force-refresh and normalize errors centrally.
apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config
    if (
      error.response?.status === 401 &&
      originalRequest &&
      !originalRequest._retry &&
      auth?.currentUser &&
      auth.currentUser.uid === originalRequest.requestUid
    ) {
      originalRequest._retry = true
      try {
        const refreshedToken = await getCurrentIdToken(true)
        if (refreshedToken) {
          originalRequest.headers.Authorization = `Bearer ${refreshedToken}`
          return apiClient(originalRequest)
        }
      } catch {
        // Fall through to normalized error if refresh fails
      }
    }

    const detail = error.response?.data?.detail
    const normalizedError = {
      status: error.response?.status ?? null,
      message:
        (Array.isArray(detail)
          ? detail.map((item) => item.msg).join(' ')
          : detail) ||
        error.response?.data?.message ||
        (error.response?.status >= 500
          ? 'We couldn’t complete that request. Please try again.'
          : null) ||
        (error.code === 'ECONNABORTED'
          ? 'The request timed out. Try again.'
          : 'Could not reach TrustDesk. Check your connection.'),
      data: error.response?.data ?? null,
    }
    return Promise.reject(normalizedError)
  },
)

export default apiClient
