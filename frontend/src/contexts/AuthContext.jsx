import { createContext, useCallback, useEffect, useRef, useState } from 'react'
import apiClient from '../services/api/axios'
import {
  auth,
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
  refreshProfile: async () => {},
  updateProfile: async () => {},
  logout: async () => {},
})

export function AuthProvider({ children }) {
  const [firebaseUser, setFirebaseUser] = useState(null)
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const [syncing, setSyncing] = useState(false)
  const [syncError, setSyncError] = useState(null)

  const inFlightRef = useRef({ uid: null, promise: null })
  const lastRestoredUidRef = useRef(null)

  const restoreOrSyncSession = useCallback(
    async (targetFirebaseUser, force = false) => {
      if (!targetFirebaseUser || !targetFirebaseUser.emailVerified) {
        setUser(null)
        setSyncError(null)
        return null
      }

      const uid = targetFirebaseUser.uid
      if (
        !force &&
        inFlightRef.current.uid === uid &&
        inFlightRef.current.promise
      ) {
        return inFlightRef.current.promise
      }

      const task = (async () => {
        setSyncing(true)
        setSyncError(null)

        try {
          const idToken = await targetFirebaseUser.getIdToken()
          const authHeader = { Authorization: `Bearer ${idToken}` }

          try {
            const meResponse = await apiClient.get('/api/auth/me', {
              headers: authHeader,
            })
            if (auth?.currentUser?.uid !== uid) return null
            setUser(meResponse.data)
            lastRestoredUidRef.current = uid
            return meResponse.data
          } catch (meError) {
            if (meError?.status === 404) {
              const sessionResponse = await apiClient.post(
                '/api/auth/session',
                {},
                { headers: authHeader },
              )
              if (auth?.currentUser?.uid !== uid) return null
              setUser(sessionResponse.data)
              lastRestoredUidRef.current = uid
              return sessionResponse.data
            }
            throw meError
          }
        } catch (error) {
          if (auth?.currentUser?.uid !== uid) return null
          setUser(null)
          lastRestoredUidRef.current = null
          setSyncError(
            error?.message ||
              'Unable to restore your TrustDesk profile. Please try again.',
          )
          return null
        } finally {
          setSyncing(false)
          if (inFlightRef.current.uid === uid) {
            inFlightRef.current = { uid: null, promise: null }
          }
        }
      })()

      inFlightRef.current = { uid, promise: task }
      return task
    },
    [],
  )

  useEffect(() => {
    let active = true

    const unsubscribe = subscribeToAuthChanges(async (fbUser) => {
      if (!active) return

      setFirebaseUser(fbUser)

      if (!fbUser || !fbUser.emailVerified) {
        lastRestoredUidRef.current = null
        inFlightRef.current = { uid: null, promise: null }
        setUser(null)
        setSyncError(null)
        setLoading(false)
        return
      }

      if (lastRestoredUidRef.current === fbUser.uid) {
        setLoading(false)
        return
      }

      setLoading(true)
      await restoreOrSyncSession(fbUser)
      if (active) {
        setLoading(false)
      }
    })

    return () => {
      active = false
      unsubscribe()
    }
  }, [restoreOrSyncSession])

  const retrySync = useCallback(async () => {
    if (!firebaseUser) return null
    return restoreOrSyncSession(firebaseUser, true)
  }, [firebaseUser, restoreOrSyncSession])

  const refreshProfile = useCallback(async () => {
    if (!firebaseUser || !firebaseUser.emailVerified) return null
    const idToken = await firebaseUser.getIdToken()
    const response = await apiClient.get('/api/auth/me', {
      headers: { Authorization: `Bearer ${idToken}` },
    })
    setUser(response.data)
    return response.data
  }, [firebaseUser])

  const updateProfile = useCallback(
    async (updates) => {
      if (!firebaseUser || !firebaseUser.emailVerified) {
        throw new Error('You must be signed in to update your profile.')
      }
      const idToken = await firebaseUser.getIdToken()
      const response = await apiClient.patch('/api/auth/me', updates, {
        headers: { Authorization: `Bearer ${idToken}` },
      })
      setUser(response.data)
      return response.data
    },
    [firebaseUser],
  )

  const logout = useCallback(async () => {
    if (user) sessionStorage.removeItem('trustdesk_org_' + user.id)
    await firebaseLogout()
    lastRestoredUidRef.current = null
    inFlightRef.current = { uid: null, promise: null }
    setFirebaseUser(null)
    setUser(null)
    setSyncError(null)
  }, [user])

  const isAuthenticated = Boolean(
    firebaseUser &&
    firebaseUser.emailVerified &&
    user?.firebase_uid === firebaseUser.uid &&
    !syncError,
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
        refreshProfile,
        updateProfile,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}
