import { ArrowLeft } from 'lucide-react'
import { Button } from '../ui/Button'

export function PlaceholderView({ title, description, routePath }) {
  return (
    <section className="mx-auto max-w-2xl px-4 py-20 sm:px-6 lg:px-8">
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-8">
        <span className="inline-block rounded-md border border-blue-500/30 bg-blue-500/10 px-2.5 py-1 text-xs font-mono text-blue-300">
          {routePath}
        </span>
        <h1 className="mt-4 text-2xl font-semibold tracking-tight text-white">
          {title}
        </h1>
        <p className="mt-2 text-sm leading-relaxed text-slate-400">
          {description}
        </p>
        <div className="mt-6">
          <Button to="/" variant="secondary" size="sm">
            <ArrowLeft className="h-4 w-4" />
            <span>Back to Home</span>
          </Button>
        </div>
      </div>
    </section>
  )
}
