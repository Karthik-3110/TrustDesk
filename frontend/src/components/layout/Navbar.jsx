import { lazy, Suspense, useState, useEffect } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import {
  Menu,
  X,
  LogOut,
  Moon,
  Sun,
  Files,
  Inbox,
  Globe2,
  ClipboardList,
  PanelLeft,
  Users,
  Settings2,
  LayoutDashboard,
  UserCircle,
  Send,
} from 'lucide-react'
import { BrandLogo } from '../common/BrandLogo'
import { useAuth } from '../../hooks/useAuth'
import { useOrganization } from '../../hooks/useOrganization'

const BellLink = lazy(() =>
  import('../../features/exchange/Shared').then((m) => ({
    default: m.BellLink,
  })),
)

export function Navbar() {
  const { user, isAuthenticated, logout } = useAuth()
  const { organizations, activeOrganization: org } = useOrganization()
  const [open, setOpen] = useState(false)
  const [dark, setDark] = useState(
    () => localStorage.getItem('td-theme') === 'dark',
  )
  const [compact, collapse] = useState(
    () => localStorage.getItem('td-compact') === 'true',
  )
  const navigate = useNavigate()
  const location = useLocation()
  useEffect(() => {
    setOpen(false)
    document
      .querySelectorAll('.workspace-bar [popover]:popover-open')
      .forEach((el) => el.hidePopover())
  }, [location])
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('td-theme', dark ? 'dark' : 'light')
  }, [dark])
  useEffect(() => {
    const screen = window.matchMedia('(max-width:60rem)')
    const close = () => setOpen(false)
    screen.addEventListener('change', close)
    return () => screen.removeEventListener('change', close)
  }, [])
  const theme = (
    <button
      className="icon"
      title={dark ? 'Light mode' : 'Dark mode'}
      aria-label={dark ? 'Light mode' : 'Dark mode'}
      onClick={() => setDark(!dark)}
    >
      {dark ? <Sun /> : <Moon />}
    </button>
  )
  const toggle = (
    <button
      className="icon toggle"
      aria-expanded={open}
      aria-label="Navigation"
      onClick={() => setOpen(!open)}
    >
      {open ? <X /> : <Menu />}
    </button>
  )
  const id = org?.organization_id
  const target = (path) => (id ? path + '?org=' + encodeURIComponent(id) : path)
  const link = (path, label, Icon, end = false) => (
    <NavLink
      to={target(path)}
      end={end}
      className="navlink"
      title={label}
      aria-label={label}
    >
      <Icon />
      <span>{label}</span>
    </NavLink>
  )
  if (!isAuthenticated)
    return (
      <header className="top">
        <div className="top-inner">
          <BrandLogo />
          {toggle}
          <nav className={open ? 'opened' : ''}>
            <NavLink to="/explore">Explore organizations</NavLink>
          </nav>
          <div className="actions">
            {theme}
            <NavLink to="/login">Sign in</NavLink>
            <NavLink to="/register" className="btn primary">
              Create account
            </NavLink>
          </div>
        </div>
      </header>
    )

  const can = (permission) => org?.permissions.includes(permission)
  const title = compact ? 'Expand sidebar' : 'Collapse sidebar'
  return (
    <>
      <aside className={'side' + (compact ? ' compact' : '')}>
        <div className="spread">
          <BrandLogo to={id ? target('/organization') : '/personal'} />
          <button
            className="icon collapse-side"
            aria-label={title}
            title={title}
            onClick={() => {
              collapse(!compact)
              localStorage.setItem('td-compact', String(!compact))
            }}
          >
            <PanelLeft />
          </button>
        </div>
        <nav
          id="workspace-menu"
          aria-label="Workspace"
          className={open ? 'opened' : ''}
          onKeyDown={(e) => {
            if (open && e.key === 'Tab') {
              const items = e.currentTarget.querySelectorAll('select,a')
              const first = items[0],
                last = items[items.length - 1]
              if (e.shiftKey && e.target === first) {
                e.preventDefault()
                last.focus()
              }
              if (!e.shiftKey && e.target === last) {
                e.preventDefault()
                first.focus()
              }
            }
            if (e.key === 'Escape') {
              setOpen(false)
              document.getElementById('drawer-toggle')?.focus()
            }
          }}
        >
          <select
            aria-label="Switch workspace"
            title={org?.name || 'Personal Workspace'}
            value={id || ''}
            onChange={(e) =>
              navigate(
                e.target.value
                  ? '/organization?org=' + encodeURIComponent(e.target.value)
                  : '/personal',
              )
            }
          >
            <option value="">Personal Workspace</option>
            {organizations.map((item) => (
              <option key={item.organization_id} value={item.organization_id}>
                {item.name}
              </option>
            ))}
          </select>
          {id ? (
            <>
              {link('/organization', 'Dashboard', LayoutDashboard, true)}
              {can('documents.read') &&
                link('/organization/documents', 'Documents', Files)}
              {can('requests.read') &&
                link('/organization/requests', 'Requests', ClipboardList)}
              {can('submissions.read') &&
                link('/organization/incoming', 'Submissions', Inbox)}
              {can('members.invite') &&
                link('/organization/team', 'Team', Users)}
              {can('organization.update') &&
                link('/organization/settings', 'Settings', Settings2)}
            </>
          ) : (
            <>
              {link('/personal', 'Overview', UserCircle, true)}
              {link('/explore', 'Explore', Globe2)}
              {link(
                location.pathname.endsWith('/invited')
                  ? '/personal/requests/invited'
                  : '/personal/requests/available',
                'Requests',
                ClipboardList,
              )}
              {link('/my-submissions', 'My Submissions', Send)}
            </>
          )}
        </nav>
      </aside>
      <header className="workspace-bar">
        <button
          id="drawer-toggle"
          className="icon toggle"
          aria-label="Navigation"
          aria-controls="workspace-menu"
          aria-expanded={open}
          onClick={() => {
            setOpen(!open)
            if (!open)
              requestAnimationFrame(() =>
                document.querySelector('#workspace-menu select')?.focus(),
              )
          }}
        >
          {open ? <X /> : <Menu />}
        </button>
        <strong className="truncate mr-auto">
          {org?.name || 'Personal Workspace'}
        </strong>
        {theme}
        <Suspense fallback={<span className="icon" />}>
          <BellLink accountUrl={target('/notifications')} />
        </Suspense>
        <button
          className="avatar"
          title="Account menu"
          aria-label="Account menu"
          popoverTarget="account-menu"
        >
          {(user.full_name || user.email).slice(0, 1).toUpperCase()}
        </button>
        <div popover="auto" id="account-menu" className="flyout">
          <div className="stack">
            <div>
              <strong>{user.full_name}</strong>
              <p className="text-muted">{user.email}</p>
            </div>
            <NavLink className="link" to={target('/profile')}>
              Profile
            </NavLink>
            <button
              className="btn"
              onClick={async () => {
                await logout()
                window.location.replace('/login')
              }}
            >
              <LogOut />
              Sign out
            </button>
          </div>
        </div>
      </header>
      {open && (
        <button
          aria-label="Close navigation"
          className="drawer-shade"
          onClick={() => setOpen(false)}
        />
      )}
    </>
  )
}
