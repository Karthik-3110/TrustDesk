import {Directory} from '../features/exchange/Lists'
import {Notices} from '../features/exchange/Shared'
import {Requests} from '../features/exchange/Builder'
import {Apply,Application,Security} from '../features/exchange/Portal'
import {Personal} from '../pages/Workspaces'
import { lazy, Suspense, useEffect } from 'react'
import { Link, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { ProtectedRoute } from '../components/auth/ProtectedRoute'
import { MainLayout } from '../components/layout/MainLayout'
import { PendingInvitationsSection } from '../components/common/PendingInvitationsSection'
import { useAuth } from '../hooks/useAuth'
import { useOrganization } from '../hooks/useOrganization'
import {
  hasSuperAdminToken,
  revokeSuperAdminKeepalive,
} from '../services/api/superadmin'

const LandingPage = lazy(() =>
  import('../pages/public/LandingPage').then((module) => ({
    default: module.LandingPage,
  })),
)
const ExploreOrganizationsPage = lazy(() =>
  import('../pages/public/ExploreOrganizationsPage').then((module) => ({
    default: module.ExploreOrganizationsPage,
  })),
)
const PublicOrganizationPage = lazy(() =>
  import('../pages/public/PublicOrganizationPage').then((module) => ({
    default: module.PublicOrganizationPage,
  })),
)
const PublicDocumentReaderPage = lazy(() =>
  import('../pages/public/PublicDocumentReaderPage').then((module) => ({
    default: module.PublicDocumentReaderPage,
  })),
)
const Login = lazy(() =>
  import('../pages/auth/Login').then((module) => ({ default: module.Login })),
)
const Register = lazy(() =>
  import('../pages/auth/Register').then((module) => ({
    default: module.Register,
  })),
)
const ForgotPassword = lazy(() =>
  import('../pages/auth/ForgotPassword').then((module) => ({
    default: module.ForgotPassword,
  })),
)
const OrganizationPage = lazy(() =>
  import('../pages/organization/OrganizationPage').then((module) => ({
    default: module.OrganizationPage,
  })),
)
const OrganizationDocumentsPage = lazy(() =>
  import('../pages/organization/OrganizationDocumentsPage').then((module) => ({
    default: module.OrganizationDocumentsPage,
  })),
)
const OrganizationMembersPage = lazy(() =>
  import('../pages/organization/OrganizationMembersPage').then((module) => ({
    default: module.OrganizationMembersPage,
  })),
)
const RequestOrganizationPage = lazy(() =>
  import('../pages/onboarding/RequestOrganizationPage').then((module) => ({
    default: module.RequestOrganizationPage,
  })),
)
const MyRequestsPage = lazy(() =>
  import('../pages/onboarding/MyRequestsPage').then((module) => ({
    default: module.MyRequestsPage,
  })),
)
const RequestDetailPage = lazy(() =>
  import('../pages/onboarding/RequestDetailPage').then((module) => ({
    default: module.RequestDetailPage,
  })),
)
const OutsiderPage = lazy(() =>
  import('../pages/outsider/OutsiderPage').then((module) => ({
    default: module.OutsiderPage,
  })),
)
const ProfilePage = lazy(() =>
  import('../pages/profile/ProfilePage').then((module) => ({
    default: module.ProfilePage,
  })),
)
const SuperAdminEntryPage = lazy(() =>
  import('../pages/superadmin/SuperAdminEntryPage').then((module) => ({
    default: module.SuperAdminEntryPage,
  })),
)
const SuperAdminDashboardPage = lazy(() =>
  import('../pages/superadmin/SuperAdminDashboardPage').then((module) => ({
    default: module.SuperAdminDashboardPage,
  })),
)
const LibraryAssistant = lazy(() =>
  import('../pages/public/LibraryAssistant').then((module) => ({
    default: module.LibraryAssistant,
  })),
)
const PublicSettings = lazy(() =>
  import('../pages/organization/PublicSettings').then((module) => ({
    default: module.PublicSettings,
  })),
)

function Denied() {
  return (
    <section className="page stack">
      <h1>Access restricted</h1>
      <p>You don’t have access to this page.</p>
      <Link className="btn" to="/profile">
        Go to profile
      </Link>
    </section>
  )
}

export function AppRoutes() {
  const { loading: restoring } = useAuth()
  const { activeOrganization: org, loading } = useOrganization()
  const { pathname } = useLocation()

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
        <Navigate to="/organization" replace />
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
        <Route
          path="/admin"
          element={<Navigate to="/superadmin" replace />}
        />

        {/* Regular TrustDesk application routes */}
        <Route
          path="*"
          element={
            <MainLayout>
              <Routes>
                <Route path="/" element={<LandingPage />} />
                <Route path="/explore" element={<ExploreOrganizationsPage />} />
                <Route path="/assistant" element={<LibraryAssistant />} />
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
                <Route path="/requests" element={account(<MyRequestsPage />)} />
                <Route
                  path="/requests/new"
                  element={account(<RequestOrganizationPage />)}
                />
                <Route
                  path="/requests/:requestId"
                  element={account(<RequestDetailPage />)}
                />
                <Route path="/available" element={account(<Directory />)} />
                <Route path="/invited" element={account(<Directory mode="invited"/>)} />
                <Route path="/apply/:id" element={<Apply/>} />
                <Route path="/my-submissions" element={account(<Directory mode="mine"/>)} />
                <Route path="/my-submissions/:id" element={account(<Application/>)} />
                <Route path="/notifications" element={account(<Notices/>)} />
                <Route path="/organization/requests" element={workspace(<Directory mode="requests"/>,['owner','admin','document_manager'])} />
                <Route path="/organization/requests/:id" element={workspace(<Requests/>,['owner','admin','document_manager'])} />
                <Route path="/organization/incoming" element={workspace(<Directory mode="incoming"/>,['owner','admin','reviewer'])} />
                <Route path="/organization/incoming/security" element={workspace(<Security/>,['owner','admin'])} />
                <Route path="/organization/incoming/:id" element={workspace(<Application staff/>,['owner','admin','reviewer'])} />
                <Route path="/personal" element={account(<Personal/>)}/>
                <Route path="/organization" element={account(<OrganizationPage />)} />
                <Route
                  path="/organization/documents"
                  element={workspace(<OrganizationDocumentsPage />)}
                />
                <Route
                  path="/organization/submissions"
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
                  element={workspace(<OrganizationMembersPage />)}
                />
                <Route
                  path="/invitations"
                  element={account(
                    <section className="page stack">
                      <h1>Invitations</h1>
                      <PendingInvitationsSection />
                    </section>,
                  )}
                />
                <Route path="/outsider" element={account(<OutsiderPage />)} />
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
