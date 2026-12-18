import { Link } from 'react-router-dom'
import { ShieldCheck } from 'lucide-react'

export function BrandLogo({ to = '/' }) {
  return (
    <Link
      to={to}
      className="inline-flex items-center gap-2.5 text-slate-100 hover:text-white transition-colors"
    >
      <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-600/15 border border-blue-500/30 text-blue-400">
        <ShieldCheck className="h-5 w-5" />
      </span>
      <span className="text-lg font-semibold tracking-tight">TrustDesk</span>
    </Link>
  )
}
