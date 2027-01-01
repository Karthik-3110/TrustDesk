import {
  createContext,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react'
import { useLocation } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'
import {
  acceptMyInvitationApi,
  fetchMyInvitations,
  rejectMyInvitationApi,
} from '../services/api/invitations'
import {
  fetchOrganizations,
  updateOrganizationApi,
} from '../services/api/organizations'

export const OrganizationContext = createContext({
  organizations: [],
  activeOrganization: null,
  pendingInvitations: [],
  loading: false,
  error: null,

  refreshOrganizations: async () => {},
  refreshInvitations: async () => {},
  acceptInvitation: async () => {},
  rejectInvitation: async () => {},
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

  const invitationRevision = useRef(0)
  const workspaceRevision = useRef(0)

  const refreshInvitations = useCallback(async () => {
    if (!isAuthenticated) {
      setPendingInvitations([])
      return []
    }
    const revision = ++invitationRevision.current
    try {
      setInvitationError(null)
      const list = await fetchMyInvitations()
      if (revision !== invitationRevision.current) return []
      setPendingInvitations(list)
      return list
    } catch (err) {
      if (revision === invitationRevision.current)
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

    const revision = ++workspaceRevision.current
    setLoading(true)
    setError(null)
    try {
      const [list] = await Promise.all([
        fetchOrganizations(),
        refreshInvitations(),
      ])
      if (revision !== workspaceRevision.current) return []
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
      if (revision !== workspaceRevision.current) return []
      setError(err?.message || 'Unable to load organizations.')
      return []
    } finally {
      if (revision === workspaceRevision.current) setLoading(false)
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

  const acceptInvitation = useCallback(
    async (invitationId) => {
      const result = await acceptMyInvitationApi(invitationId)
      invitationRevision.current++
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
    [refreshOrganizations, ACTIVE_ORG_STORAGE_KEY],
  )

  const rejectInvitation = useCallback(async (invitationId) => {
    const result = await rejectMyInvitationApi(invitationId)
    invitationRevision.current++
    setPendingInvitations((prev) =>
      prev.filter((inv) => inv.id !== invitationId),
    )
    return result
  }, [])

  const updateOrganization = useCallback(async (organizationId, payload) => {
    const updated = await updateOrganizationApi(organizationId, payload)
    workspaceRevision.current++
    setLoading(false)
    setOrganizations((prev) =>
      prev.map((org) =>
        org.organization_id === organizationId ? updated : org,
      ),
    )
    return updated
  }, [])

  const { pathname, search } = useLocation()
  const param = new URLSearchParams(search).get('org')
  const scoped =
    /^\/organization(?:\/|$)/.test(pathname) ||
    (param && ['/notifications', '/profile'].includes(pathname))
  const requested = param ?? activeOrgId
  const activeOrganization = useMemo(
    () =>
      scoped
        ? organizations.find((item) => item.organization_id === requested) ||
          null
        : null,
    [organizations, requested, scoped],
  )
  useEffect(() => {
    if (activeOrganization) {
      setActiveOrgId(activeOrganization.organization_id)
      sessionStorage.setItem(
        ACTIVE_ORG_STORAGE_KEY,
        activeOrganization.organization_id,
      )
    }
  }, [activeOrganization, ACTIVE_ORG_STORAGE_KEY])

  return (
    <OrganizationContext.Provider
      value={{
        organizations,
        activeOrganization,
        pendingInvitations,
        invitationError,
        loading,
        error,

        refreshOrganizations,
        refreshInvitations,
        acceptInvitation,
        rejectInvitation,
        updateOrganization,
      }}
    >
      {children}
    </OrganizationContext.Provider>
  )
}
