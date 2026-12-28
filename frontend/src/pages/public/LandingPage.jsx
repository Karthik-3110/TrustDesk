import { Link } from 'react-router-dom'
import { ArrowRight, FolderOpen, LogIn } from 'lucide-react'
import { useAuth } from '../../hooks/useAuth'
import { Directory } from './ExploreOrganizationsPage'

export function LandingPage() {
  const { isAuthenticated } = useAuth()
  return (
    <section className="page">
      <div className="hero">
        <span className="kicker">TrustDesk public library</span>
        <h1>Find an organization or document</h1>
        <p>
          Browse published policies, forms and reports, or open an organization
          to submit a file privately.
        </p>
      </div>
      <div className="library">
        <Directory />
        <aside className="panel stack">
          <FolderOpen className="text-brand" size={25} />
          <h2>Your workspace</h2>
          <p className="muted">
            Manage internal files, review submissions and publish documents with
            your team.
          </p>
          <Link
            className="btn primary"
            to={isAuthenticated ? '/organization' : '/login'}
          >
            {isAuthenticated ? <ArrowRight /> : <LogIn />}
            {isAuthenticated ? 'Open workspace' : 'Sign in to workspace'}
          </Link>
          <Link className="link" to="/requests/new">
            Request an organization →
          </Link>
        </aside>
      </div>
    </section>
  )
}
