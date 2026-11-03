import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { api } from '../lib/api'
import { EmptyState, LoadingBlock, RetryNotice } from './states'

interface QueueEntry {
  id: string
  short_id: string
  full_name: string
  age: number
  gender: string
  intake_chief_complaint: string | null
  allergies: string[]
  registered_at: string
  waiting_minutes: number
}

const REFRESH_MS = 15000

/**
 * "Waiting now": patients the front desk has registered for this doctor who
 * haven't started a consultation. Refreshes itself every 15 seconds.
 */
export function WaitingQueue() {
  const navigate = useNavigate()
  const [rows, setRows] = useState<QueueEntry[] | null>(null)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      setRows(await api<QueueEntry[]>('/api/patients/queue'))
      setError('')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load the waiting list')
    }
  }, [])

  useEffect(() => {
    load()
    const t = window.setInterval(() => {
      if (!document.hidden) load()
    }, REFRESH_MS)
    return () => window.clearInterval(t)
  }, [load])

  return (
    <section
      aria-label="Waiting now"
      className="mt-8 overflow-hidden rounded-2xl border border-rule/80 bg-white/90 shadow-[0_10px_30px_-22px_rgba(22,33,28,0.4)]"
    >
      <div className="flex items-center justify-between border-b border-rule bg-wash px-6 py-3">
        <p className="font-mono text-[12px] font-semibold uppercase tracking-[0.16em] text-ink">
          Waiting now{rows && rows.length > 0 ? ` · ${rows.length}` : ''}
        </p>
        <span className="flex items-center gap-1.5 font-mono text-[11px] font-semibold uppercase tracking-[0.12em] text-seal">
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-seal" />
          Live
        </span>
      </div>

      {error && rows === null && (
        <div className="p-4">
          <RetryNotice message={error} onRetry={load} />
        </div>
      )}
      {rows === null && !error && (
        <div className="px-6 pb-4">
          <LoadingBlock label="Loading waiting list" rows={2} />
        </div>
      )}
      {rows !== null && rows.length === 0 && (
        <EmptyState
          title="No one is waiting"
          body="Patients registered at the front desk appear here automatically."
        />
      )}
      {rows !== null && rows.length > 0 && (
        <ul className="divide-y divide-rule">
          {rows.map((p, idx) => (
            <li key={p.id} className="flex flex-wrap items-center gap-4 px-6 py-4">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-seal/10 font-mono text-[13px] font-bold text-seal">
                {idx + 1}
              </span>
              <div className="min-w-[180px] flex-1">
                <p className="text-[16px] font-bold text-ink">
                  {p.full_name}{' '}
                  <span className="font-mono text-xs font-semibold text-graphite">
                    ({p.short_id})
                  </span>
                </p>
                <p className="text-sm font-medium text-graphite">
                  {p.age} yrs · {p.gender}
                  {p.intake_chief_complaint ? ` · ${p.intake_chief_complaint}` : ''}
                </p>
              </div>
              {p.allergies.length > 0 && (
                <span className="rounded-full border border-flag bg-flag/10 px-3 py-1 text-[12px] font-bold text-flag">
                  Allergy: {p.allergies.join(', ')}
                </span>
              )}
              <span
                className={`font-mono text-[12px] font-bold ${
                  p.waiting_minutes >= 20 ? 'text-flag' : 'text-graphite'
                }`}
              >
                {p.waiting_minutes < 1 ? 'Just arrived' : `${p.waiting_minutes} min`}
              </span>
              <button
                type="button"
                onClick={() => navigate(`/app/patients/${p.id}`)}
                className="rounded-xl bg-gradient-to-b from-[#14705b] to-seal px-4 py-2 font-mono text-[12px] font-semibold uppercase tracking-[0.1em] text-paper"
              >
                Open
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
