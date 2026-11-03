import { useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'

import { Modal } from './Modal'

/**
 * A button that asks "Doctor or Receptionist?" in a popup before sending the
 * person to the matching sign-in (mode="signin") or sign-up (mode="signup")
 * page. Used for every "Sign In" / "Get Started" button on the public pages.
 */
export function RoleChooserButton({
  mode,
  className,
  children,
}: {
  mode: 'signin' | 'signup'
  className?: string
  children: ReactNode
}) {
  const [open, setOpen] = useState(false)
  const navigate = useNavigate()

  function choose(path: string) {
    setOpen(false)
    navigate(path)
  }

  const options = [
    {
      label: 'Doctor',
      blurb:
        mode === 'signin'
          ? 'See patients, record consultations and manage case sheets.'
          : 'Create a doctor account to document your consultations.',
      path: mode === 'signin' ? '/login' : '/register',
      icon: (
        <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M6 3v6a4 4 0 0 0 8 0V3" />
          <path d="M10 13v2a5 5 0 0 0 10 0v-1" />
          <circle cx="20" cy="12" r="2" />
        </svg>
      ),
    },
    {
      label: 'Receptionist',
      blurb:
        mode === 'signin'
          ? 'Register patients and send them to the right doctor.'
          : 'Create a front-desk account to register and route patients.',
      path: mode === 'signin' ? '/receptionist/login' : '/receptionist/register',
      icon: (
        <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <circle cx="12" cy="8" r="4" />
          <path d="M4 21a8 8 0 0 1 16 0" />
        </svg>
      ),
    },
  ]

  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className={className}>
        {children}
      </button>

      {open && (
        <Modal
          title={mode === 'signin' ? 'Sign in as' : 'Get started as'}
          onClose={() => setOpen(false)}
        >
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            {options.map((o) => (
              <button
                key={o.label}
                type="button"
                onClick={() => choose(o.path)}
                className="group flex flex-col items-start rounded-2xl border border-rule bg-white p-6 text-left shadow-sm transition-all hover:-translate-y-1 hover:border-seal hover:shadow-[0_18px_40px_-22px_rgba(15,92,74,0.5)]"
              >
                <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-seal/10 text-seal transition-colors group-hover:bg-seal group-hover:text-paper">
                  {o.icon}
                </span>
                <span className="mt-4 font-display text-2xl font-semibold text-ink">
                  {o.label}
                </span>
                <span className="mt-1 text-[14px] leading-relaxed text-graphite">
                  {o.blurb}
                </span>
              </button>
            ))}
          </div>
        </Modal>
      )}
    </>
  )
}
