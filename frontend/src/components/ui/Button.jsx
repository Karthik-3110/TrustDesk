import { Link } from 'react-router-dom'
import { cn } from '../../utils/cn'

const variants = {
  primary:
    'bg-brand text-white hover:bg-brand-dark active:bg-teal-700   border border-teal-500/40',
  secondary:
    'bg-surface text-ink hover:bg-soft active:bg-surface border border-line hover:border-line',
  ghost:
    'bg-transparent text-muted hover:text-ink hover:bg-soft border border-transparent',
}

const sizes = {
  sm: 'px-3.5 py-2 text-sm rounded-md',
  md: 'px-5 py-2.5 text-sm rounded-md',
  lg: 'px-6 py-3 text-base rounded-md',
}

export function Button({
  children,
  variant = 'primary',
  size = 'md',
  to,
  className,
  type = 'button',
  ...props
}) {
  const classes = cn(
    'inline-flex items-center justify-center gap-2 font-medium transition-all duration-150 focus-visible:outline-brand focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:ring-offset-2 focus-visible:ring-offset-slate-950 disabled:opacity-50 disabled:pointer-events-none cursor-pointer',
    variants[variant],
    sizes[size],
    className,
  )

  if (to) {
    return (
      <Link to={to} className={classes} {...props}>
        {children}
      </Link>
    )
  }

  return (
    <button type={type} className={classes} {...props}>
      {children}
    </button>
  )
}
