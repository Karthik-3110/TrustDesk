import { lazy, Suspense, useEffect } from 'react'
import { Link, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { ProtectedRoute } from '../components/auth/ProtectedRoute'
import { MainLayout } from '../components/layout/MainLayout'
import { useAuth } from '../hooks/useAuth'
import { useOrganization } from '../hooks/useOrganization'
import {
  hasSuperAdminToken,
  revokeSuperAdminKeepalive,
} from '../services/api/superadmin'

function lazyPage(load, name) {
  return lazy(async () => ({ default: (await load())[name] }))
}

const Notices = lazyPage(() => import('../features/exchange/Shared'), 'Notices')
const LandingPage = lazyPage(
  () => import('../pages/public/LandingPage'),
  'LandingPage',
)
const ExploreOrganizationsPage = lazyPage(
  () => import('../pages/public/ExploreOrganizationsPage'),
  'ExploreOrganizationsPage',
)
const PublicOrganizationPage = lazyPage(
  () => import('../pages/public/PublicOrganizationPage'),
  'PublicOrganizationPage',
)
const PublicDocumentReaderPage = lazyPage(
  () => import('../pages/public/PublicDocumentReaderPage'),
  'PublicDocumentReaderPage',
)
const Login = lazyPage(() => import('../pages/auth/Login'), 'Login')
const Register = lazyPage(() => import('../pages/auth/Register'), 'Register')
const ForgotPassword = lazyPage(
  () => import('../pages/auth/ForgotPassword'),
  'ForgotPassword',
)
const Knowledge = lazyPage(
  () => import('../features/ai/Dashboards'),
  'Knowledge',
)
const OrganizationPage = lazyPage(
  () => import('../pages/organization/OrganizationPage'),
  'OrganizationPage',
)
const OrganizationDocumentsPage = lazyPage(
  () => import('../pages/organization/OrganizationDocumentsPage'),
  'OrganizationDocumentsPage',
)
const OrganizationMembersPage = lazyPage(
  () => import('../pages/organization/OrganizationMembersPage'),
  'OrganizationMembersPage',
)
const RequestOrganizationPage = lazyPage(
  () => import('../pages/onboarding/RequestOrganizationPage'),
  'RequestOrganizationPage',
)
const OutsiderPage = lazyPage(
  () => import('../pages/outsider/OutsiderPage'),
  'OutsiderPage',
)
const ProfilePage = lazyPage(
  () => import('../pages/profile/ProfilePage'),
  'ProfilePage',
)
const SuperAdminEntryPage = lazyPage(
  () => import('../pages/superadmin/SuperAdminEntryPage'),
  'SuperAdminEntryPage',
)
const SuperAdminDashboardPage = lazyPage(
  () => import('../pages/superadmin/SuperAdminDashboardPage'),
  'SuperAdminDashboardPage',
)
const PublicSettings = lazyPage(
  () => import('../pages/organization/PublicSettings'),
  'PublicSettings',
)
const Directory = lazyPage(
  () => import('../features/exchange/Lists'),
  'Directory',
)
const Requests = lazyPage(
  () => import('../features/exchange/Builder'),
  'Requests',
)
const Apply = lazyPage(() => import('../features/exchange/Portal'), 'Apply')
const Application = lazyPage(
  () => import('../features/exchange/Portal'),
  'Application',
)
const Security = lazyPage(
  () => import('../features/exchange/Portal'),
  'Security',
)
const Personal = lazyPage(() => import('../pages/Workspaces'), 'Personal')
function Denied() {
  return (
    <section className="page stack">
      <h1>Access restricted</h1>
      <p>You don’t have access to this page.</p>
      <Link className="btn" to="/personal">
        Return to Overview
      </Link>
    </section>
  )
}

export function AppRoutes() {
  const { loading: restoring } = useAuth()
  const { activeOrganization: org, loading } = useOrganization()
  const { pathname, search, hash } = useLocation()
  const params = new URLSearchParams(search)
  function redirect(path) {
    const target = new URL(path, window.location.origin)
    for (const [key, value] of params)
      if (!target.searchParams.has(key)) target.searchParams.set(key, value)
    return (
      <Navigate
        replace
        to={target.pathname + target.search + (target.hash || hash)}
      />
    )
  }

  // Immediately clear & revoke temporary Super Admin session when leaving /superadmin*
  useEffect(() => {
    if (!pathname.startsWith('/superadmin') && hasSuperAdminToken()) {
      revokeSuperAdminKeepalive()
    }
  }, [pathname])

  if (restoring)
    return (
      <p className="page" role="status">
        Opening TrustDesk…
      </p>
    )
  const account = (component) => <ProtectedRoute>{component}</ProtectedRoute>
  const workspace = (component, roles) =>
    account(
      loading && !org ? (
        <p className="page">Loading workspace…</p>
      ) : !org ? (
        <Denied />
      ) : !params.has('org') ? (
        redirect(pathname + '?org=' + encodeURIComponent(org.organization_id))
      ) : roles && !roles.includes(org.role) ? (
        <Denied />
      ) : (
        component
      ),
    )
  return (
    <Suspense
      fallback={
        <p className="page" role="status">
          Loading…
        </p>
      }
    >
      <Routes>
        {/* Independent Super Admin routes — rendered completely outside MainLayout */}
        <Route path="/superadmin" element={<SuperAdminEntryPage />} />
        <Route
          path="/superadmin/dashboard"
          element={<SuperAdminDashboardPage />}
        />
        <Route
          path="/super-admin/login"
          element={<Navigate to="/superadmin" replace />}
        />
        <Route
          path="/super-admin/dashboard"
          element={<Navigate to="/superadmin" replace />}
        />
        <Route
          path="/super-admin/organizations/new"
          element={<Navigate to="/superadmin" replace />}
        />
        <Route path="/admin" element={<Navigate to="/superadmin" replace />} />

        {/* Regular TrustDesk application routes */}
        <Route
          path="*"
          element={
            <MainLayout>
              <Routes>
                <Route path="/" element={<LandingPage />} />
                <Route path="/explore" element={<ExploreOrganizationsPage />} />
                <Route
                  path="/assistant"
                  element={<Navigate to="/explore" replace />}
                />
                <Route
                  path="/explore/organizations/:slug"
                  element={<PublicOrganizationPage />}
                />
                <Route
                  path="/explore/documents/:documentId"
                  element={<PublicDocumentReaderPage />}
                />
                <Route path="/login" element={<Login />} />
                <Route path="/register" element={<Register />} />
                <Route path="/forgot-password" element={<ForgotPassword />} />
                <Route path="/profile" element={account(<ProfilePage />)} />
                <Route
                  path="/requests"
                  element={redirect('/personal#applications')}
                />
                <Route
                  path="/requests/new"
                  element={account(<RequestOrganizationPage />)}
                />
                <Route
                  path="/requests/:requestId"
                  element={account(<RequestOrganizationPage />)}
                />
                <Route
                  path="/available"
                  element={redirect('/personal/requests/available')}
                />
                <Route
                  path="/invited"
                  element={redirect('/personal/requests/invited')}
                />
                <Route
                  path="/personal/requests/available"
                  element={account(<Directory />)}
                />
                <Route
                  path="/personal/requests/invited"
                  element={account(<Directory mode="invited" />)}
                />
                <Route path="/apply/:id" element={<Apply />} />
                <Route
                  path="/my-submissions"
                  element={account(<Directory mode="mine" />)}
                />
                <Route
                  path="/my-submissions/:id"
                  element={account(<Application />)}
                />
                <Route path="/notifications" element={account(<Notices />)} />
                <Route
                  path="/organization/assistant"
                  element={<Navigate to="/explore" replace />}
                />
                <Route
                  path="/organization/knowledge"
                  element={redirect('/organization/documents/knowledge')}
                />
                <Route
                  path="/organization/documents/knowledge"
                  element={workspace(<Knowledge org={org?.organization_id} />, [
                    'admin',
                    'owner',
                  ])}
                />
                <Route
                  path="/organization/requests"
                  element={workspace(<Directory mode="requests" />, [
                    'owner',
                    'admin',
                    'document_manager',
                  ])}
                />
                <Route
                  path="/organization/requests/:id"
                  element={workspace(<Requests />, [
                    'owner',
                    'admin',
                    'document_manager',
                  ])}
                />
                <Route
                  path="/organization/incoming"
                  element={workspace(<Directory mode="incoming" />, [
                    'owner',
                    'admin',
                    'reviewer',
                  ])}
                />
                <Route
                  path="/organization/incoming/security"
                  element={workspace(<Security />, ['owner', 'admin'])}
                />
                <Route
                  path="/organization/incoming/:id"
                  element={workspace(<Application staff />, [
                    'owner',
                    'admin',
                    'reviewer',
                  ])}
                />
                <Route path="/personal" element={account(<Personal />)} />
                <Route
                  path="/organization"
                  element={workspace(<OrganizationPage />)}
                />
                <Route
                  path="/organization/documents"
                  element={workspace(<OrganizationDocumentsPage />)}
                />
                <Route
                  path="/organization/submissions"
                  element={redirect('/organization/incoming/direct')}
                />
                <Route
                  path="/organization/incoming/direct"
                  element={workspace(<OrganizationDocumentsPage external />, [
                    'owner',
                    'admin',
                    'reviewer',
                  ])}
                />
                <Route
                  path="/organization/settings"
                  element={workspace(<PublicSettings />, ['owner', 'admin'])}
                />
                <Route
                  path="/organization/members"
                  element={redirect('/organization/team')}
                />
                <Route
                  path="/organization/invitations"
                  element={redirect('/organization/team/invitations')}
                />
                <Route
                  path="/organization/public-settings"
                  element={redirect('/organization/settings#public-profile')}
                />
                <Route
                  path="/organization/team/invitations"
                  element={workspace(<OrganizationMembersPage pending />, [
                    'owner',
                    'admin',
                  ])}
                />
                <Route
                  path="/organization/team"
                  element={workspace(<OrganizationMembersPage />)}
                />
                <Route
                  path="/invitations"
                  element={redirect('/personal#invitations')}
                />
                <Route
                  path="/outsider"
                  element={redirect('/my-submissions/direct')}
                />
                <Route
                  path="/my-submissions/direct"
                  element={account(<OutsiderPage />)}
                />
                <Route
                  path="*"
                  element={
                    <section className="page stack">
                      <h1>Page not found</h1>
                      <Link to="/" className="btn">
                        Return home
                      </Link>
                    </section>
                  }
                />
              </Routes>
            </MainLayout>
          }
        />
      </Routes>
    </Suspense>
  )
}
