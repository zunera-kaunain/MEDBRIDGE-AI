import { useState } from 'react'
import { Link, useLocation } from 'react-router-dom'

import { api } from '../../lib/api'
import { Button, CaseSheet, ErrorNotice, Field } from '../../components/ui'

interface NavState {
  email?: string
  role?: 'doctor' | 'receptionist'
}

/** Shown right after sign-up: "we sent you a link", with a resend option. */
export default function CheckEmail() {
  const state = (useLocation().state ?? {}) as NavState
  const role = state.role === 'receptionist' ? 'receptionist' : 'doctor'
  const loginPath = role === 'receptionist' ? '/receptionist/login' : '/login'

  const [email, setEmail] = useState(state.email ?? '')
  const [sentTo] = useState(state.email ?? '')
  const [busy, setBusy] = useState(false)
  const [info, setInfo] = useState('')
  const [error, setError] = useState('')

  async function resend() {
    setBusy(true)
    setError('')
    setInfo('')
    try {
      await api('/auth/resend-verification', {
        method: 'POST',
        body: { email, role },
        auth: false,
      })
      setInfo('A new link is on its way. Check your inbox and spam folder.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not resend the link')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="relative flex min-h-screen items-center justify-center px-4 py-12">
      <CaseSheet
        eyebrow="MedBridge AI · One more step"
        title="Check your email"
        subtitle={
          sentTo
            ? `We sent a confirmation link to ${sentTo}. Open it to activate your account.`
            : 'Enter your email and we will send you a new confirmation link.'
        }
        footer={
          <Link to={loginPath} className="text-seal underline underline-offset-2">
            Back to sign in
          </Link>
        }
      >
        <div className="space-y-5">
          {error && <ErrorNotice message={error} />}
          {info && (
            <p role="status" className="border-l-2 border-seal bg-[#e4ece8] px-3 py-2 text-sm font-medium text-ink">
              {info}
            </p>
          )}
          {!sentTo && (
            <Field
              label="Email"
              name="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          )}
          <p className="text-[14px] leading-relaxed text-graphite">
            The link works for 24 hours. Didn't get it? Check your spam folder, or
            send another one.
          </p>
          <Button type="button" loading={busy} disabled={!email} onClick={resend}>
            Resend email
          </Button>
        </div>
      </CaseSheet>
    </div>
  )
}
