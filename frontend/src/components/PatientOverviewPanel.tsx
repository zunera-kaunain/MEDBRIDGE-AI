import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { api } from '../lib/api'
import { EmptyState, LoadingBlock, RetryNotice } from './states'

interface VisitSummary {
  session_id: string
  visit_date: string
  chief_complaint: string | null
  symptoms: string[]
  diagnosis: string[]
  medications: string[]
  followup: string | null
}

interface Overview {
  brief: {
    allergies: string[]
    intake_complaint: string | null
    visit_count: number
    last_visit: VisitSummary | null
    recent_diagnoses: string[]
    next_followup: string | null
  }
  timeline: VisitSummary[]
}

/** Server times are UTC; add the 'Z' if it is missing so the browser converts. */
function toDate(s: string): Date {
  return new Date(/(Z|[+-]\d{2}:?\d{2})$/.test(s) ? s : s + 'Z')
}

const fmtDate = (s: string) =>
  toDate(s).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-1 border-b border-rule/70 py-3 last:border-0 sm:grid-cols-[170px_1fr] sm:gap-4">
      <p className="font-mono text-[11px] font-semibold uppercase tracking-[0.14em] text-graphite">
        {label}
      </p>
      <div className="text-[15px] font-medium text-ink">{children}</div>
    </div>
  )
}

/**
 * Two cards for the patient page: a "Before you start" brief and a
 * searchable visit timeline. Both come from confirmed case sheets only.
 */
export function PatientOverviewPanel({ patientId }: { patientId: string }) {
  const navigate = useNavigate()
  const [data, setData] = useState<Overview | null>(null)
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')

  const load = useCallback(async () => {
    setError('')
    try {
      setData(await api<Overview>(`/api/patients/${patientId}/overview`))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load the patient summary')
    }
  }, [patientId])

  useEffect(() => {
    load()
  }, [load])

  const visits = useMemo(() => {
    if (!data) return []
    const q = query.trim().toLowerCase()
    if (!q) return data.timeline
    return data.timeline.filter((v) =>
      [v.chief_complaint, ...v.symptoms, ...v.diagnosis, ...v.medications, v.followup]
        .filter(Boolean)
        .join(' ')
        .toLowerCase()
        .includes(q),
    )
  }, [data, query])

  if (error) {
    return (
      <div className="mt-8">
        <RetryNotice message={error} onRetry={load} />
      </div>
    )
  }
  if (!data) {
    return (
      <div className="mt-8">
        <LoadingBlock label="Loading patient summary" rows={3} />
      </div>
    )
  }

  const b = data.brief
  const last = b.last_visit

  return (
    <>
      <section
        aria-label="Before you start"
        className="mt-8 overflow-hidden rounded-2xl border-2 border-seal/40 bg-white/95 shadow-[0_10px_30px_-22px_rgba(15,92,74,0.5)]"
      >
        <div className="border-b border-rule bg-gradient-to-r from-wash to-[#e4eee8] px-6 py-3">
          <p className="font-mono text-[12px] font-bold uppercase tracking-[0.16em] text-seal">
            Before you start
          </p>
        </div>
        <div className="px-6 py-2">
          <Row label="Allergies">
            {b.allergies.length > 0 ? (
              <span className="flex flex-wrap gap-2">
                {b.allergies.map((a) => (
                  <span
                    key={a}
                    className="rounded-full border border-flag bg-flag/10 px-3 py-0.5 text-[13px] font-bold text-flag"
                  >
                    {a}
                  </span>
                ))}
              </span>
            ) : (
              <span className="text-graphite">None recorded</span>
            )}
          </Row>
          {b.intake_complaint && <Row label="Front desk note">{b.intake_complaint}</Row>}
          {last ? (
            <>
              <Row label="Last visit">
                {fmtDate(last.visit_date)}
                {last.chief_complaint ? ` · ${last.chief_complaint}` : ''}
              </Row>
              {b.recent_diagnoses.length > 0 && (
                <Row label="Recent diagnoses">{b.recent_diagnoses.join(', ')}</Row>
              )}
              {last.medications.length > 0 && (
                <Row label="Medicines last time">
                  <ul className="list-disc space-y-0.5 pl-5">
                    {last.medications.map((m, i) => (
                      <li key={i}>{m}</li>
                    ))}
                  </ul>
                </Row>
              )}
              {(b.next_followup || last.followup) && (
                <Row label="Follow-up">
                  {b.next_followup ? `Due ${fmtDate(b.next_followup)}` : last.followup}
                </Row>
              )}
            </>
          ) : (
            <Row label="History">First visit. No confirmed case sheets yet.</Row>
          )}
        </div>
      </section>

      <section
        aria-label="Visit timeline"
        className="mt-6 overflow-hidden rounded-2xl border border-rule/80 bg-white/90 shadow-[0_10px_30px_-22px_rgba(22,33,28,0.4)]"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rule bg-wash px-6 py-3">
          <p className="font-mono text-[12px] font-bold uppercase tracking-[0.16em] text-ink">
            Timeline · {data.timeline.length} confirmed {data.timeline.length === 1 ? 'visit' : 'visits'}
          </p>
          {data.timeline.length > 0 && (
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search symptom, diagnosis or medicine"
              aria-label="Search the timeline"
              className="w-full rounded-lg border border-rule bg-white px-3 py-1.5 text-[14px] outline-none focus:border-seal sm:w-72"
            />
          )}
        </div>

        {data.timeline.length === 0 ? (
          <EmptyState
            title="No confirmed visits yet"
            body="Once a case sheet is confirmed, the visit appears here."
          />
        ) : visits.length === 0 ? (
          <EmptyState title="No visits match that search" body="Try a different word." />
        ) : (
          <ol className="relative px-6 py-5">
            <span aria-hidden="true" className="absolute bottom-6 left-[34px] top-6 w-0.5 bg-rule" />
            {visits.map((v) => (
              <li key={v.session_id} className="relative pb-6 pl-10 last:pb-0">
                <span
                  aria-hidden="true"
                  className="absolute left-[3px] top-1.5 h-4 w-4 rounded-full border-4 border-white bg-seal shadow"
                />
                <p className="font-mono text-[12px] font-bold uppercase tracking-[0.12em] text-seal">
                  {fmtDate(v.visit_date)}
                </p>
                <p className="mt-1 text-[16px] font-bold text-ink">
                  {v.chief_complaint ?? 'Visit'}
                </p>
                {v.diagnosis.length > 0 && (
                  <p className="mt-1 flex flex-wrap gap-2">
                    {v.diagnosis.map((d) => (
                      <span
                        key={d}
                        className="rounded-full border border-seal/40 bg-seal/10 px-3 py-0.5 text-[13px] font-semibold text-seal"
                      >
                        {d}
                      </span>
                    ))}
                  </p>
                )}
                {v.medications.length > 0 && (
                  <ul className="mt-2 list-disc space-y-0.5 pl-5 text-[14px] font-medium text-graphite">
                    {v.medications.map((m, i) => (
                      <li key={i}>{m}</li>
                    ))}
                  </ul>
                )}
                {v.followup && (
                  <p className="mt-2 text-[14px] font-medium text-graphite">
                    Follow-up: {v.followup}
                  </p>
                )}
                <button
                  type="button"
                  onClick={() => navigate(`/app/sessions/${v.session_id}/report`)}
                  className="mt-2 font-mono text-[12px] font-semibold uppercase tracking-[0.1em] text-seal underline underline-offset-2"
                >
                  Open case sheet
                </button>
              </li>
            ))}
          </ol>
        )}
      </section>
    </>
  )
}
