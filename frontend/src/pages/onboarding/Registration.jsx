import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import api from '../../services/api/axios'

const channelName = 'trustdesk-registration'
const pausedMessage =
  'Organization registrations are temporarily paused. You can continue using your personal workspace or access your existing organizations.'

// Notify other tabs to fetch the authoritative flag, never accept a flag from a peer.
export function registrationChanged() {
  if (!window.BroadcastChannel) return
  const channel = new BroadcastChannel(channelName)
  channel.postMessage('refresh')
  channel.close()
}

export function useRegistration(active = true) {
  const [status, setStatus] = useState('checking')
  const current = useRef(null)
  const refresh = useCallback(async () => {
    current.current?.abort()
    const controller = new AbortController()
    current.current = controller
    try {
      const { data } = await api.get(
        '/api/organization-requests/availability',
        { signal: controller.signal },
      )
      if (!controller.signal.aborted) {
        setStatus(
          data.accept_requests === true
            ? 'open'
            : data.accept_requests === false
              ? 'paused'
              : 'unavailable',
        )
      }
    } catch {
      if (!controller.signal.aborted) setStatus('unavailable')
    }
  }, [])

  useEffect(() => {
    if (!active) return
    const visible = () => {
      if (!document.hidden) refresh()
    }
    const initial = setTimeout(refresh, 0)
    const poll = setInterval(visible, 15000)
    const channel = window.BroadcastChannel && new BroadcastChannel(channelName)
    if (channel) channel.onmessage = refresh
    window.addEventListener('focus', visible)
    window.addEventListener('pageshow', visible)
    document.addEventListener('visibilitychange', visible)
    return () => {
      clearTimeout(initial)
      clearInterval(poll)
      current.current?.abort()
      channel?.close()
      window.removeEventListener('focus', visible)
      window.removeEventListener('pageshow', visible)
      document.removeEventListener('visibilitychange', visible)
    }
  }, [active, refresh])

  function handlePause(error) {
    if (
      error?.status !== 409 ||
      error.data?.code !== 'ORGANIZATION_REGISTRATION_PAUSED'
    )
      return false
    current.current?.abort()
    setStatus('paused')
    return true
  }
  return { status, refresh, handlePause }
}

export function RegistrationNotice({ status, refresh }) {
  if (status === 'unavailable')
    return (
      <p role="alert">
        Unable to check organization registration.{' '}
        <button type="button" className="link" onClick={refresh}>
          Try again
        </button>
      </p>
    )
  return (
    <p role="status">
      {status === 'checking'
        ? 'Checking registration availability...'
        : pausedMessage}
    </p>
  )
}

export function RegistrationLink({
  to = '/requests/new',
  className = 'btn',
  children = 'Apply for an organization',
}) {
  const registration = useRegistration()
  if (registration.status === 'open')
    return (
      <Link className={className} to={to}>
        {children}
      </Link>
    )
  return (
    <div className="stack">
      <button type="button" disabled className={className}>
        {children}
      </button>
      <RegistrationNotice {...registration} />
    </div>
  )
}
