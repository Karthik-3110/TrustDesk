import { createContext, useCallback, useEffect, useMemo, useState } from 'react'
import { useAuth } from '../hooks/useAuth'
import {
  acceptMyInvitationApi,
  fetchMyInvitations,
  rejectMyInvitationApi,
} from '../services/api/invitations'
import {
  createOrganizationApi,
  fetchOrganizations,
  updateOrganizationApi,
} from '../services/api/organizations'

export const OrganizationContext = createContext({
  organizations: [],
  activeOrganization: null,
  pendingInvitations: [],
  loading: false,
  error: null,
  selectOrganization: () => {},
  refreshOrganizations: async () => {},
  refreshInvitations: async () => {},
  acceptInvitation: async () => {},
  rejectInvitation: async () => {},
  createOrganization: async () => {},
  updateOrganization: async () => {},
})

export function OrganizationProvider({ children }) {
  const { user } = useAuth()
  return <WorkspaceState key={user?.id || 'visitor'}>{children}</WorkspaceState>
}

function WorkspaceState({ children }) {
  const { isAuthenticated, user } = useAuth()
  const ACTIVE_ORG_STORAGE_KEY = 'trustdesk_org_' + (user?.id || 'visitor')
  const [organizations, setOrganizations] = useState([])
  const [pendingInvitations, setPendingInvitations] = useState([])
  const [activeOrgId, setActiveOrgId] = useState(() =>
    sessionStorage.getItem(ACTIVE_ORG_STORAGE_KEY),
  )
  const [loading, setLoading] = useState(isAuthenticated)
  const [error, setError] = useState(null)
  const [invitationError, setInvitationError] = useState(null)

  const refreshInvitations = useCallback(async () => {
    if (!isAuthenticated) {
      setPendingInvitations([])
      return []
    }
    try {
      setInvitationError(null)
      const list = await fetchMyInvitations()
      setPendingInvitations(list)
      return list
    } catch (err) {
      setInvitationError(err.message)
      return []
    }
  }, [isAuthenticated])

  const refreshOrganizations = useCallback(async () => {
    if (!isAuthenticated) {
      setOrganizations([])
      setPendingInvitations([])
      setError(null)
      return []
    }

    setLoading(true)
    setError(null)
    try {
      const [list] = await Promise.all([
        fetchOrganizations(),
        refreshInvitations(),
      ])
      setOrganizations(list)
      setActiveOrgId((prevId) => {
        const match = list.find((org) => org.organization_id === prevId)
        const nextId = match
          ? match.organization_id
          : list[0]?.organization_id || null
        if (nextId) {
          sessionStorage.setItem(ACTIVE_ORG_STORAGE_KEY, nextId)
        } else {
          sessionStorage.removeItem(ACTIVE_ORG_STORAGE_KEY)
        }
        return nextId
      })
      return list
    } catch (err) {
      setError(err?.message || 'Unable to load organizations.')
      return []
    } finally {
      setLoading(false)
    }
  }, [isAuthenticated, refreshInvitations, ACTIVE_ORG_STORAGE_KEY])

  useEffect(() => {
    if (isAuthenticated) {
      const timer = setTimeout(refreshOrganizations, 0)
      return () => clearTimeout(timer)
    } else {
      setOrganizations([])
      setPendingInvitations([])
      setActiveOrgId(null)
      setError(null)
      sessionStorage.removeItem(ACTIVE_ORG_STORAGE_KEY)
    }
  }, [isAuthenticated, refreshOrganizations])

  const selectOrganization = useCallback(
    (organizationId) => {
      const exists = organizations.some(
        (org) => org.organization_id === organizationId,
      )
      if (!exists) return
      setActiveOrgId(organizationId)
      sessionStorage.setItem(ACTIVE_ORG_STORAGE_KEY, organizationId)
    },
    [organizations],
  )

  const acceptInvitation = useCallback(
    async (invitationId) => {
      const result = await acceptMyInvitationApi(invitationId)
      setPendingInvitations((prev) =>
        prev.filter((inv) => inv.id !== invitationId),
      )
      const list = await refreshOrganizations()
      if (
        result?.organization_id &&
        list.some((o) => o.organization_id === result.organization_id)
      ) {
        setActiveOrgId(result.organization_id)
        sessionStorage.setItem(ACTIVE_ORG_STORAGE_KEY, result.organization_id)
      }
      return result
    },
    [refreshOrganizations],
  )

  const rejectInvitation = useCallback(async (invitationId) => {
    const result = await rejectMyInvitationApi(invitationId)
    setPendingInvitations((prev) =>
      prev.filter((inv) => inv.id !== invitationId),
    )
    return result
  }, [])

  const createOrganization = useCallback(async (payload) => {
    const created = await createOrganizationApi(payload)
    setOrganizations((prev) => [...prev, created])
    setActiveOrgId(created.organization_id)
    sessionStorage.setItem(ACTIVE_ORG_STORAGE_KEY, created.organization_id)
    return created
  }, [])

  const updateOrganization = useCallback(async (organizationId, payload) => {
    const updated = await updateOrganizationApi(organizationId, payload)
    setOrganizations((prev) =>
      prev.map((org) =>
        org.organization_id === organizationId ? updated : org,
      ),
    )
    return updated
  }, [])

  const activeOrganization = useMemo(
    () =>
      organizations.find((org) => org.organization_id === activeOrgId) || null,
    [organizations, activeOrgId],
  )

  return (
    <OrganizationContext.Provider
      value={{
        organizations,
        activeOrganization,
        pendingInvitations,
        invitationError,
        loading,
        error,
        selectOrganization,
        refreshOrganizations,
        refreshInvitations,
        acceptInvitation,
        rejectInvitation,
        createOrganization,
        updateOrganization,
      }}
    >
      {children}
    </OrganizationContext.Provider>
  )
}
