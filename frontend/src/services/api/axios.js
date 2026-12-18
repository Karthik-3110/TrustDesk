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
    if (!config.headers.Authorization && auth?.currentUser) {
      const token = await getCurrentIdToken(false)
      if (token) {
        config.headers.Authorization = `Bearer ${token}`
      }
    }
    return config
  },
  (error) => Promise.reject(error)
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
      auth?.currentUser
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

    const normalizedError = {
      status: error.response?.status ?? null,
      message:
        error.response?.data?.detail ||
        error.response?.data?.message ||
        error.message ||
        'An unexpected network error occurred.',
      data: error.response?.data ?? null,
    }
    return Promise.reject(normalizedError)
  }
)

export default apiClient
