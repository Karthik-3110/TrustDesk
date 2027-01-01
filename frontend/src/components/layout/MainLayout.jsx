import { Suspense } from 'react'
import { useLocation } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import { useOrganization } from '../../hooks/useOrganization'
import { Navbar } from './Navbar'

export function MainLayout({ children }) {
  const { user, isAuthenticated } = useAuth()
  const { activeOrganization: org } = useOrganization()
  const { pathname } = useLocation()
  const scoped = pathname.startsWith('/organization')
  const scope = [
    user?.id,
    scoped && org?.organization_id,
    scoped && org?.role,
    pathname,
  ].join('/')
  return (
    <div className={isAuthenticated ? 'shell signed' : 'shell'}>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <Navbar />
      <main id="main" key={scope}>
        <Suspense
          fallback={
            <p className="page" role="status">
              Loading...
            </p>
          }
        >
          {children}
        </Suspense>
      </main>
    </div>
  )
}
