import {BellLink} from '../../features/exchange/Shared'
import { useState, useEffect } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import {
  Menu,
  X,
  LogOut,
  Moon,
  Sun,
  Files,
  Inbox,
  Globe2,
  Mail,
  Users,
  Settings2,
  LayoutDashboard,
  MessagesSquare,
  UserCircle,
  Building2,
  Send,
} from 'lucide-react'
import { BrandLogo } from '../common/BrandLogo'
import { useAuth } from '../../hooks/useAuth'
import { useOrganization } from '../../hooks/useOrganization'

export function Navbar() {
  const { isAuthenticated, logout } = useAuth()
  const {
    organizations,
    activeOrganization: org,
    selectOrganization,
    pendingInvitations,
  } = useOrganization()
  const [open, setOpen] = useState(false)
  const [dark, setDark] = useState(
    () => localStorage.getItem('td-theme') === 'dark',
  )
  const location = useLocation()
  useEffect(() => {
    setOpen(false)
  }, [location])
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('td-theme', dark ? 'dark' : 'light')
  }, [dark])
  const theme = (
    <button
      className="icon"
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
  const link = (path, label, Icon) => (
    <NavLink to={path} end className="navlink">
      <Icon />
      {label}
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
            <NavLink to="/assistant">Library assistant</NavLink>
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
  return (
    <header
      className="side"
      onKeyDown={(e) => {
        if (e.key === 'Escape') setOpen(false)
      }}
    >
      <div className="spread">
        <BrandLogo to="/personal" />
        {theme}
        {toggle}
      </div>
      <nav className={open ? 'opened' : ''}>
        {org && (
          <select
            aria-label="Switch organization"
            value={org.organization_id}
            onChange={(e) => {
              selectOrganization(e.target.value)
              setOpen(false)
            }}
          >
            {organizations.map((item) => (
              <option key={item.organization_id} value={item.organization_id}>
                {item.name}
              </option>
            ))}
          </select>
        )}
        <small>Personal workspace</small>
        {link('/personal','Overview',UserCircle)}
        {link('/available','Available Requests',Files)}
        {link('/invited','Invited Requests',Mail)}
        {link('/my-submissions','My Submissions',Send)}
        <BellLink/>
        <small>Organization</small>
        {link('/organization', 'Dashboard', LayoutDashboard)}
        {org?.permissions?.includes('requests.read') && link('/organization/requests','Document Requests',Files)}
        {org?.permissions?.includes('submissions.read') && link('/organization/incoming','Incoming Submissions',Inbox)}
        {org && link('/organization/assistant', 'AI Assistant', MessagesSquare)}
        {org && ['owner','admin'].includes(org.role) && link('/organization/knowledge', 'Knowledge Base', Files)}
        {org && link('/organization/documents', 'Documents', Files)}
        {org &&
          ['owner', 'admin', 'reviewer'].includes(org.role) &&
          link('/organization/submissions', 'Direct file inbox', Inbox)}
        {org && link('/organization/members', 'Members', Users)}
        {link(
          '/invitations',
          'Invitations' +
            (pendingInvitations.length
              ? ' (' + pendingInvitations.length + ')'
              : ''),
          Mail,
        )}
        {org &&
          ['owner', 'admin'].includes(org.role) &&
          link('/organization/settings', 'Public settings', Settings2)}
        {link('/requests', 'Applications', Building2)}
        <small>Public library</small>
        {link('/explore', 'Explore organizations', Globe2)}
        {link('/assistant', 'Library assistant', MessagesSquare)}
        {link('/outsider', 'Direct uploads', Send)}
        <small>Account</small>
        {link('/profile', 'Profile', UserCircle)}
        <button
          className="navlink"
          onClick={async () => {
            await logout()
            window.location.replace('/login')
          }}
        >
          <LogOut />
          Sign out
        </button>
      </nav>
    </header>
  )
}
