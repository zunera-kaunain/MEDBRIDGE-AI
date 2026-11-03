import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { api } from '../../lib/api'
import { CaseSheet } from '../../components/ui'

/** Landing page for the link in the confirmation email. */
export default function VerifyEmail() {
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const role = params.get('role') === 'receptionist' ? 'receptionist' : 'doctor'
  const loginPath = role === 'receptionist' ? '/receptionist/login' : '/login'

  const [state, setState] = useState<'working' | 'ok' | 'error'>(token ? 'working' : 'error')
  const [message, setMessage] = useState(token ? '' : 'This link is missing its token.')

  useEffect(() => {
    if (!token) return
    api('/auth/verify-email', { method: 'POST', body: { token, role }, auth: false })
      .then(() => setState('ok'))
      .catch((err) => {
        setMessage(err instanceof Error ? err.message : 'Could not confirm your email')
        setState('error')
      })
  }, [token, role])

  return (
    <div className="relative flex min-h-screen items-center justify-center px-4 py-12">
      <CaseSheet
        eyebrow="MedBridge AI · Email confirmation"
        title={state === 'ok' ? 'Email confirmed' : state === 'error' ? 'Link problem' : 'Confirming…'}
        subtitle={
          state === 'ok'
            ? 'Your account is ready.'
            : state === 'error'
              ? message
              : 'One moment while we confirm your email.'
        }
        footer={
          state === 'error' ? (
            <Link to="/check-email" state={{ role }} className="text-seal underline underline-offset-2">
              Send me a new link
            </Link>
          ) : undefined
        }
      >
        {state === 'ok' && (
          <Link
            to={loginPath}
            className="block rounded-xl bg-gradient-to-b from-[#14705b] to-seal px-6 py-3 text-center font-mono text-[13px] font-semibold uppercase tracking-[0.1em] text-paper"
          >
            Continue to sign in
          </Link>
        )}
      </CaseSheet>
    </div>
  )
}
