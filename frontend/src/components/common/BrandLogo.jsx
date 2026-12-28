import { Link } from 'react-router-dom'

export function BrandLogo({ to = '/' }) {
  return (
    <Link className="brand" to={to}>
      <img alt="" width="30" height="32" src="/favicon.svg" />
      TrustDesk
    </Link>
  )
}
