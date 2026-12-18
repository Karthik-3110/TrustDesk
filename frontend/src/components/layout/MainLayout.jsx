import { Navbar } from './Navbar'

export function MainLayout({ children }) {
  return (
    <div className="min-h-screen flex flex-col bg-slate-950 text-slate-100">
      <Navbar />
      <main className="flex-1">{children}</main>
      <footer className="border-t border-slate-900 bg-slate-950 py-6">
        <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 flex flex-col sm:flex-row items-center justify-between gap-2 text-xs text-slate-500">
          <span>TrustDesk</span>
          <span>Multi-tenant trust &amp; verification workspace</span>
        </div>
      </footer>
    </div>
  )
}
