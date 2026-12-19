import {
  createContext,
  useCallback,
  useEffect,
  useMemo,
  useState,
} from 'react'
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

const ACTIVE_ORG_STORAGE_KEY = 'trustdesk_active_org_id'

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
  const { isAuthenticated } = useAuth()
  const [organizations, setOrganizations] = useState([])
  const [pendingInvitations, setPendingInvitations] = useState([])
  const [activeOrgId, setActiveOrgId] = useState(() =>
    sessionStorage.getItem(ACTIVE_ORG_STORAGE_KEY)
  )
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const refreshInvitations = useCallback(async () => {
    if (!isAuthenticated) {
      setPendingInvitations([])
      return []
    }
    try {
      const list = await fetchMyInvitations()
      setPendingInvitations(list)
      return list
    } catch {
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
      const [list, invList] = await Promise.all([
        fetchOrganizations(),
        fetchMyInvitations().catch(() => []),
      ])
      setOrganizations(list)
      setPendingInvitations(invList)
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
  }, [isAuthenticated])

  useEffect(() => {
    if (isAuthenticated) {
      refreshOrganizations()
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
        (org) => org.organization_id === organizationId
      )
      if (!exists) return
      setActiveOrgId(organizationId)
      sessionStorage.setItem(ACTIVE_ORG_STORAGE_KEY, organizationId)
    },
    [organizations]
  )

  const acceptInvitation = useCallback(
    async (invitationId) => {
      const result = await acceptMyInvitationApi(invitationId)
      setPendingInvitations((prev) =>
        prev.filter((inv) => inv.id !== invitationId)
      )
      const list = await refreshOrganizations()
      if (result?.organization_id && list.some((o) => o.organization_id === result.organization_id)) {
        setActiveOrgId(result.organization_id)
        sessionStorage.setItem(ACTIVE_ORG_STORAGE_KEY, result.organization_id)
      }
      return result
    },
    [refreshOrganizations]
  )

  const rejectInvitation = useCallback(async (invitationId) => {
    const result = await rejectMyInvitationApi(invitationId)
    setPendingInvitations((prev) =>
      prev.filter((inv) => inv.id !== invitationId)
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
        org.organization_id === organizationId ? updated : org
      )
    )
    return updated
  }, [])

  const activeOrganization = useMemo(
    () =>
      organizations.find((org) => org.organization_id === activeOrgId) || null,
    [organizations, activeOrgId]
  )

  return (
    <OrganizationContext.Provider
      value={{
        organizations,
        activeOrganization,
        pendingInvitations,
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
