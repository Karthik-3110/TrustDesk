import { Navigate, Route, Routes } from 'react-router-dom'
import { ProtectedRoute } from '../components/auth/ProtectedRoute'
import { MainLayout } from '../components/layout/MainLayout'
import { LandingPage } from '../pages/public/LandingPage'
import { ExploreOrganizationsPage } from '../pages/public/ExploreOrganizationsPage'
import { PublicOrganizationPage } from '../pages/public/PublicOrganizationPage'
import { PublicDocumentReaderPage } from '../pages/public/PublicDocumentReaderPage'
import { Login } from '../pages/auth/Login'
import { Register } from '../pages/auth/Register'
import { ForgotPassword } from '../pages/auth/ForgotPassword'
import { OrganizationPage } from '../pages/organization/OrganizationPage'
import { OrganizationDocumentsPage } from '../pages/organization/OrganizationDocumentsPage'
import { OrganizationMembersPage } from '../pages/organization/OrganizationMembersPage'
import { RequestOrganizationPage } from '../pages/onboarding/RequestOrganizationPage'
import { MyRequestsPage } from '../pages/onboarding/MyRequestsPage'
import { RequestDetailPage } from '../pages/onboarding/RequestDetailPage'
import { OutsiderPage } from '../pages/outsider/OutsiderPage'
import { ProfilePage } from '../pages/profile/ProfilePage'
import { AdminPage } from '../pages/admin/AdminPage'

export function AppRoutes() {
  return (
    <MainLayout>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/explore" element={<ExploreOrganizationsPage />} />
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
        <Route
          path="/profile"
          element={
            <ProtectedRoute>
              <ProfilePage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/requests"
          element={
            <ProtectedRoute>
              <MyRequestsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/requests/new"
          element={
            <ProtectedRoute>
              <RequestOrganizationPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/requests/:requestId"
          element={
            <ProtectedRoute>
              <RequestDetailPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/organization"
          element={
            <ProtectedRoute>
              <OrganizationPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/organization/documents"
          element={
            <ProtectedRoute>
              <OrganizationDocumentsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/organization/members"
          element={
            <ProtectedRoute>
              <OrganizationMembersPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/outsider"
          element={
            <ProtectedRoute>
              <OutsiderPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/admin"
          element={
            <ProtectedRoute>
              <AdminPage />
            </ProtectedRoute>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </MainLayout>
  )
}
