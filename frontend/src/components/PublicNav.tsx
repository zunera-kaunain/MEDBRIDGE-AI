import { Link, useLocation, useNavigate } from 'react-router-dom'

import { useAuth } from '../lib/auth'
import { RoleChooserButton } from './RoleChooser'
import { useReceptionistAuth } from '../lib/receptionistAuth'

/**
 * Shared header for About/Contact (and Landing) — session-aware so signing
 * in doesn't make those pages feel like you've left the app. A signed-in
 * doctor or receptionist gets their own nav + sign out here; a signed-out
 * visitor gets the marketing nav with Sign In / Get Started.
 */
function navItemClass(active: boolean) {
  return `font-mono text-[11px] uppercase tracking-[0.14em] ${
    active ? 'text-seal' : 'text-graphite hover:text-ink'
  }`
}

export function PublicNav({ marketing = false }: { marketing?: boolean } = {}) {
  // marketing: always show the public (signed-out) header, even when someone is
  // signed in. The landing page uses this so it stays a plain landing page.
  const location = useLocation()
  const navigate = useNavigate()
  const { doctor, signOut: doctorSignOut } = useAuth()
  const { receptionist, signOut: receptionistSignOut } = useReceptionistAuth()

  if (receptionist && !marketing) {
    return (
      <div className="border-b border-rule/70 bg-white/75 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1560px] flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-4 sm:px-6 sm:py-5">
          <div className="flex flex-wrap items-baseline gap-x-5 gap-y-2 sm:gap-x-8">
            <Link
              to="/receptionist/profile"
              className="whitespace-nowrap font-display text-xl font-medium text-ink transition-opacity hover:opacity-75"
              title="Your profile"
            >
              MedBridge AI
            </Link>
            <nav className="flex items-center gap-4 sm:gap-6">
              <Link to="/receptionist" className={navItemClass(location.pathname === '/receptionist')}>
                Front desk
              </Link>
              <Link to="/about" className={navItemClass(location.pathname === '/about')}>
                About
              </Link>
              <Link to="/contact" className={navItemClass(location.pathname === '/contact')}>
                Contact
              </Link>
            </nav>
          </div>
          <button
            onClick={() => {
              navigate('/', { replace: true })
              receptionistSignOut()
            }}
            className="whitespace-nowrap font-mono text-[11px] uppercase tracking-[0.14em] text-graphite hover:text-ink"
          >
            Sign out
          </button>
        </div>
      </div>
    )
  }

  if (doctor && !marketing) {
    return (
      <div className="border-b border-rule/70 bg-white/75 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1560px] flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-4 sm:px-6 sm:py-5">
          <div className="flex flex-wrap items-baseline gap-x-5 gap-y-2 sm:gap-x-8">
            <Link
              to="/app/profile"
              className="whitespace-nowrap font-display text-xl font-medium text-ink transition-opacity hover:opacity-75"
              title="Your profile"
            >
              MedBridge AI
            </Link>
            <nav className="flex items-center gap-4 sm:gap-6">
              <Link to="/app" className={navItemClass(location.pathname === '/app')}>
                Today
              </Link>
              <Link to="/about" className={navItemClass(location.pathname === '/about')}>
                About
              </Link>
              <Link to="/contact" className={navItemClass(location.pathname === '/contact')}>
                Contact
              </Link>
            </nav>
          </div>
          <button
            onClick={() => {
              navigate('/', { replace: true })
              doctorSignOut()
            }}
            className="whitespace-nowrap font-mono text-[11px] uppercase tracking-[0.14em] text-graphite hover:text-ink"
          >
            Sign out
          </button>
        </div>
      </div>
    )
  }

  // Signed-out visitor — the marketing nav.
  return (
    <div className="sm:sticky sm:top-0 z-20 border-b border-rule/70 bg-paper/75 backdrop-blur-md">
      <div className="mx-auto flex max-w-[1560px] flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-4 sm:px-6 sm:py-5">
        <Link to="/" className="font-display text-xl font-medium text-ink">
          MedBridge AI
        </Link>
        <div className="flex flex-wrap items-center gap-6">
          <nav className="flex items-center gap-4 sm:gap-6">
            <Link to="/" className={navItemClass(location.pathname === '/')}>
              Home
            </Link>
            <Link to="/about" className={navItemClass(location.pathname === '/about')}>
              About
            </Link>
            <Link to="/contact" className={navItemClass(location.pathname === '/contact')}>
              Contact
            </Link>
          </nav>
          <span className="hidden h-4 w-px bg-rule sm:inline-block" />
          <RoleChooserButton mode="signin" className="font-mono text-[11px] uppercase tracking-[0.14em] text-graphite hover:text-ink">
Sign In
</RoleChooserButton>
          <RoleChooserButton mode="signup" className="rounded-lg border border-seal px-4 py-2 font-mono text-[11px] uppercase tracking-[0.14em] text-seal transition-colors hover:bg-seal hover:text-paper">
Get Started
</RoleChooserButton>
        </div>
      </div>
    </div>
  )
}
