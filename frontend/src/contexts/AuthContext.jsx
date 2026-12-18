import { createContext, useCallback, useEffect, useState } from 'react'
import apiClient from '../services/api/axios'
import {
  logout as firebaseLogout,
  subscribeToAuthChanges,
} from '../services/firebase/firebase'

export const AuthContext = createContext({
  firebaseUser: null,
  user: null,
  loading: true,
  syncing: false,
  syncError: null,
  isAuthenticated: false,
  retrySync: async () => {},
  syncWithBackend: async () => {},
  logout: async () => {},
})

export function AuthProvider({ children }) {
  const [firebaseUser, setFirebaseUser] = useState(null)
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const [syncing, setSyncing] = useState(false)
  const [syncError, setSyncError] = useState(null)

  const syncWithBackend = useCallback(async (targetFirebaseUser) => {
    const activeUser = targetFirebaseUser
    if (!activeUser) {
      setUser(null)
      setSyncError(null)
      return null
    }

    if (!activeUser.emailVerified) {
      setUser(null)
      setSyncError(null)
      return null
    }

    setSyncing(true)
    setSyncError(null)

    try {
      const idToken = await activeUser.getIdToken()
      const response = await apiClient.post(
        '/api/auth/session',
        {},
        {
          headers: {
            Authorization: `Bearer ${idToken}`,
          },
        }
      )
      setUser(response.data)
      return response.data
    } catch (error) {
      setUser(null)
      setSyncError(
        error?.message ||
          'Unable to synchronize your account with TrustDesk. Please try again.'
      )
      return null
    } finally {
      setSyncing(false)
    }
  }, [])

  useEffect(() => {
    let active = true

    const unsubscribe = subscribeToAuthChanges(async (fbUser) => {
      if (!active) return

      setFirebaseUser(fbUser)

      if (!fbUser || !fbUser.emailVerified) {
        setUser(null)
        setSyncError(null)
        setLoading(false)
        return
      }

      setLoading(true)
      await syncWithBackend(fbUser)
      if (active) {
        setLoading(false)
      }
    })

    return () => {
      active = false
      unsubscribe()
    }
  }, [syncWithBackend])

  const retrySync = useCallback(async () => {
    if (!firebaseUser) return null
    return syncWithBackend(firebaseUser)
  }, [firebaseUser, syncWithBackend])

  const logout = useCallback(async () => {
    await firebaseLogout()
    setFirebaseUser(null)
    setUser(null)
    setSyncError(null)
  }, [])

  const isAuthenticated = Boolean(
    firebaseUser && firebaseUser.emailVerified && user && !syncError
  )

  return (
    <AuthContext.Provider
      value={{
        firebaseUser,
        user,
        loading,
        syncing,
        syncError,
        isAuthenticated,
        retrySync,
        syncWithBackend,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}
