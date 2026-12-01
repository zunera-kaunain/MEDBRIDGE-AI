import { BACK_CLASS, BackArrow } from '../../components/BackButton'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'

import { ApiError, api } from '../../lib/api'
import { LoadingBlock, ProgressSteps, RetryNotice } from '../../components/states'
import { AppLayout } from '../../components/AppLayout'
import { Button, ErrorNotice, Chip } from '../../components/ui'
import { StampBurst } from '../../components/StampBurst'
import {
  confidenceLevel,
  type ExtractedField,
  type Medication,
  type Patient,
  type Report,
  type SafetyCheck,
} from '../../types'

const CONFIDENCE_COLOR: Record<string, string> = {
  high: 'text-seal',
  medium: 'text-caution',
  low: 'text-flag',
}

function field(text: string): ExtractedField {
  return { text, confidence: 1, transcript_offset: null, edited_by_doctor: true }
}

function emptyMedication(): Medication {
  return {
    name: field(''),
    dosage: field(''),
    frequency: field(''),
    duration: field(''),
    instructions: field(''),
  }
}

function safeFilename(name: string): string {
  return name.trim().replace(/[^a-zA-Z0-9]+/g, '_')
}


function levelClass(f: ExtractedField): string {
  if (f.edited_by_doctor) return ''
  const level = confidenceLevel(f.confidence)
  if (level === 'low') return 'rounded bg-flag/15 px-1.5 ring-1 ring-flag/50'
  if (level === 'medium') return 'rounded bg-caution/15 px-1.5 ring-1 ring-caution/50'
  return ''
}

/** How many fields the doctor should double-check (not high confidence, not yet corrected). */
function fieldsNeedingReview(r: Report): number {
  const all: (ExtractedField | null | undefined)[] = [
    r.chief_complaint,
    ...r.symptoms,
    ...r.diagnosis,
    ...r.family_history,
    r.followup.duration,
    r.followup.instructions,
  ]
  for (const m of r.medications) all.push(m.name, m.dosage, m.frequency, m.duration, m.instructions)
  return all.filter((f) => f && !f.edited_by_doctor && confidenceLevel(f.confidence) !== 'high')
    .length
}

/** Text the doctor can click to correct in place. Low-confidence text is highlighted. */
function QuickText({
  f,
  editable,
  onSave,
  className = '',
}: {
  f: ExtractedField | null | undefined
  editable: boolean
  onSave?: (text: string) => void
  className?: string
}) {
  const [editing, setEditing] = useState(false)
  const [val, setVal] = useState('')
  const skip = useRef(false)

  if (!f) return null

  function commit() {
    if (skip.current) {
      skip.current = false
      return
    }
    setEditing(false)
    const t = val.trim()
    if (f && t !== f.text) onSave?.(t)
  }

  if (editing) {
    return (
      <input
        autoFocus
        value={val}
        onChange={(e) => setVal(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === 'Enter') commit()
          if (e.key === 'Escape') {
            skip.current = true
            setEditing(false)
          }
        }}
        aria-label="Edit text"
        className="min-w-[9rem] rounded border border-seal bg-white px-2 py-0.5 text-[15px] font-medium text-ink outline-none"
      />
    )
  }

  const cls = `${levelClass(f)} ${className}`
  if (!editable || !onSave) return <span className={cls}>{f.text}</span>
  return (
    <button
      type="button"
      title="Click to correct"
      onClick={() => {
        setVal(f.text)
        setEditing(true)
      }}
      className={`${cls} cursor-text text-left hover:underline hover:decoration-dotted hover:underline-offset-4`}
    >
      {f.text}
    </button>
  )
}

function ViewField({
  label,
  field,
  editable = false,
  onSave,
}: {
  label: string
  field: ExtractedField | null
  editable?: boolean
  onSave?: (text: string) => void
}) {
  if (!field) return null
  const level = confidenceLevel(field.confidence)
  return (
    <div className="border-b border-rule py-3 last:border-0">
      <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-graphite">
        {label}
      </p>
      <div className="mt-1 flex items-baseline gap-2">
        <p className="text-[15px] text-ink">
          <QuickText f={field} editable={editable} onSave={onSave} />
        </p>
        <span className={`font-mono text-[10px] uppercase ${CONFIDENCE_COLOR[level]}`}>
          {Math.round(field.confidence * 100)}%
        </span>
      </div>
    </div>
  )
}

function EditInput({
  value,
  onChange,
  placeholder,
}: {
  value: string
  onChange: (v: string) => void
  placeholder?: string
}) {
  return (
    <input
      value={value}
      onChange={(e) => onChange(e.target.value)}
      placeholder={placeholder}
      className="w-full border-b border-rule bg-transparent py-1.5 text-[15px] outline-none placeholder:text-rule focus:border-seal"
    />
  )
}

export default function ReportPage() {
  const { sessionId } = useParams<{ sessionId: string }>()
  const navigate = useNavigate()

  const [report, setReport] = useState<Report | null>(null)
  const [loading, setLoading] = useState(true)
  const [generating, setGenerating] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState('')
  const [patientId, setPatientId] = useState<string | null>(null)
  const [patient, setPatient] = useState<Patient | null>(null)
  const [stampTrigger, setStampTrigger] = useState(0)
  const [codingIcd, setCodingIcd] = useState(false)
  const [checkingInteractions, setCheckingInteractions] = useState(false)
  const [interactionsChecked, setInteractionsChecked] = useState(false)

  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState<Report | null>(null)
  const [saving, setSaving] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [safety, setSafety] = useState<SafetyCheck | null>(null)
  const [savingQuick, setSavingQuick] = useState(false)

  const load = useCallback(async () => {
    if (!sessionId) return
    setLoading(true)
    setLoadError('')
    try {
      setReport(await api<Report>(`/api/sessions/${sessionId}/report`))
    } catch (err) {
      setReport(null)
      // 404 just means "no case sheet yet"; anything else is a real problem.
      if (!(err instanceof ApiError && err.status === 404)) {
        setLoadError(err instanceof Error ? err.message : 'Could not load the case sheet')
      }
    } finally {
      setLoading(false)
    }
  }, [sessionId])

  useEffect(() => {
    // Fetch on mount; load() sets the loading state first, on purpose.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load()
  }, [load])

  useEffect(() => {
    if (!sessionId) return
    api<{ patient_id: string }>(`/api/sessions/${sessionId}`)
      .then((s) => setPatientId(s.patient_id))
      .catch(() => {})
  }, [sessionId])

  useEffect(() => {
    if (!patientId) return
    api<Patient>(`/api/patients/${patientId}`)
      .then(setPatient)
      .catch(() => {})
  }, [patientId])

  // Live allergy + interaction screen. Re-runs whenever the medicine list changes.
  const medKey = report?.medications.map((m) => m.name.text).join('|') ?? ''
  useEffect(() => {
    if (!sessionId || !report) {
      // Clear a stale result when there is no case sheet to check.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setSafety(null)
      return
    }
    api<SafetyCheck>(`/api/sessions/${sessionId}/report/safety`)
      .then(setSafety)
      .catch(() => setSafety(null))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId, medKey, !!report])

  // Click-to-correct: apply one change to a copy of the report and save it.
  async function quickSave(change: (r: Report) => void) {
    if (!sessionId || !report) return
    const next = JSON.parse(JSON.stringify(report)) as Report
    change(next)
    setSavingQuick(true)
    setError('')
    try {
      const r = await api<Report>(`/api/sessions/${sessionId}/report`, {
        method: 'PATCH',
        body: {
          chief_complaint: next.chief_complaint,
          symptoms: next.symptoms,
          diagnosis: next.diagnosis,
          family_history: next.family_history,
          medications: next.medications,
          followup: next.followup,
        },
      })
      setReport(r)
      setInteractionsChecked(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save that change')
    } finally {
      setSavingQuick(false)
    }
  }

  async function handleGenerate() {
    if (!sessionId) return
    setGenerating(true)
    setError('')
    try {
      const r = await api<Report>(`/api/sessions/${sessionId}/report`, {
        method: 'POST',
      })
      setReport(r)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not generate case sheet')
    } finally {
      setGenerating(false)
    }
  }

  async function handleGenerateIcd() {
    if (!sessionId) return
    setCodingIcd(true)
    setError('')
    try {
      const r = await api<Report>(`/api/sessions/${sessionId}/report/icd-codes`, {
        method: 'POST',
      })
      setReport(r)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not generate ICD codes')
    } finally {
      setCodingIcd(false)
    }
  }

  async function handleCheckInteractions() {
    if (!sessionId) return
    setCheckingInteractions(true)
    setError('')
    try {
      const r = await api<Report>(`/api/sessions/${sessionId}/report/interactions`, {
        method: 'POST',
      })
      setReport(r)
      setInteractionsChecked(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not check interactions')
    } finally {
      setCheckingInteractions(false)
    }
  }

  async function handleConfirm(acknowledge = false) {
    if (!sessionId) return
    if (!acknowledge) {
      // Make the recipient visible before the (irreversible) confirm + auto-email.
      const message = patient?.email
        ? `Confirming locks this case sheet and emails it to ${patient.email}.\n\nIs that address correct?`
        : 'Confirming locks this case sheet. There is no patient email on file, so nothing will be emailed.'
      if (!window.confirm(message)) return
    }
    setConfirming(true)
    setError('')
    try {
      const r = await api<Report>(`/api/sessions/${sessionId}/report/confirm`, {
        method: 'POST',
        body: { acknowledge_warnings: acknowledge },
      })
      setReport(r)
      setStampTrigger((n) => n + 1)
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        // Server found allergy / interaction warnings: make the doctor decide.
        const ok = window.confirm(
          `${err.message}\n\nConfirm anyway? You are signing off with these warnings.`,
        )
        if (ok) {
          setConfirming(false)
          return handleConfirm(true)
        }
        setError('Not confirmed - review the safety warnings first.')
        return
      }
      setError(err instanceof Error ? err.message : 'Could not confirm case sheet')
    } finally {
      setConfirming(false)
    }
  }

  const [resending, setResending] = useState(false)

  async function handleResend() {
    if (!sessionId) return
    setResending(true)
    setError('')
    try {
      setReport(await api<Report>(`/api/sessions/${sessionId}/report/resend`, { method: 'POST' }))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not send the email')
    } finally {
      setResending(false)
    }
  }

  async function handleExportFhir() {
    if (!sessionId) return
    try {
      const bundle = await api<object>(`/api/sessions/${sessionId}/fhir`)
      const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = patient
        ? `${safeFilename(patient.full_name)}_fhir_bundle.json`
        : `fhir-bundle-${sessionId}.json`
      a.click()
      URL.revokeObjectURL(url)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not export FHIR bundle')
    }
  }

  async function handleExportPdf() {
    if (!sessionId) return
    try {
      const res = await fetch(`/api/sessions/${sessionId}/pdf`, {
        headers: { Authorization: `Bearer ${localStorage.getItem('medbridge_token')}` },
      })
      if (!res.ok) throw new Error('Could not export PDF')
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = patient
        ? `${safeFilename(patient.full_name)}_case-sheet.pdf`
        : `case-sheet-${sessionId}.pdf`
      a.click()
      URL.revokeObjectURL(url)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not export PDF')
    }
  }

  const [rxMsg, setRxMsg] = useState('')

  async function handlePrescriptionPdf() {
    if (!sessionId) return
    try {
      const res = await fetch(`/api/sessions/${sessionId}/prescription.pdf`, {
        headers: { Authorization: `Bearer ${localStorage.getItem('medbridge_token')}` },
      })
      if (!res.ok) throw new Error('Could not create the prescription')
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      window.open(url, '_blank')
      setTimeout(() => URL.revokeObjectURL(url), 60000)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create the prescription')
    }
  }

  async function handleSendPrescription() {
    if (!sessionId) return
    setRxMsg('Sending…')
    try {
      const r = await api<{ email_sent: boolean; whatsapp_sent: boolean }>(
        `/api/sessions/${sessionId}/prescription/send`,
        { method: 'POST' },
      )
      const parts = []
      if (r.email_sent) parts.push('emailed')
      if (r.whatsapp_sent) parts.push('WhatsApp note sent')
      setRxMsg(parts.length ? `Prescription ${parts.join(' and ')}.` : 'Nothing was sent. Check email and WhatsApp settings.')
    } catch (err) {
      setRxMsg('')
      setError(err instanceof Error ? err.message : 'Could not send the prescription')
    }
  }

  function startEditing() {
    if (!report) return
    setDraft(JSON.parse(JSON.stringify(report)) as Report)
    setError('')
    setEditing(true)
  }

  function cancelEditing() {
    setDraft(null)
    setEditing(false)
    setError('')
  }

  async function saveEdits() {
    if (!sessionId || !draft) return
    setSaving(true)
    setError('')
    try {
      const r = await api<Report>(`/api/sessions/${sessionId}/report`, {
        method: 'PATCH',
        body: {
          chief_complaint: draft.chief_complaint,
          symptoms: draft.symptoms,
          diagnosis: draft.diagnosis,
          family_history: draft.family_history,
          medications: draft.medications,
          followup: draft.followup,
        },
      })
      setReport(r)
      setEditing(false)
      setDraft(null)
      setInteractionsChecked(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save changes')
    } finally {
      setSaving(false)
    }
  }

  if (loading) {
    return (
      <AppLayout>
        <LoadingBlock label="Loading case sheet" rows={5} />
      </AppLayout>
    )
  }

  return (
    <AppLayout back="none">
      <StampBurst trigger={stampTrigger} label="Confirmed" />

      {patientId && (
        <button
          onClick={() => navigate(`/app/patients/${patientId}`)}
          className={`${BACK_CLASS} mb-3`}
>
<BackArrow />
Back to patient
</button>
      )}

      <div className="flex items-end justify-between">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-graphite">
            Consultation Case Sheet
          </p>
          <h1 className="mt-1.5 font-display text-3xl font-medium">
            {report ? 'Case Sheet' : 'Generate Case Sheet'}
          </h1>
        </div>
        {report && !report.confirmed && !editing && (
          <button
            onClick={startEditing}
            className="border border-rule px-4 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-graphite transition-colors hover:bg-wash"
          >
            Edit
          </button>
        )}
      </div>

      {error && (
        <div className="mt-4">
          <ErrorNotice message={error} />
        </div>
      )}

      {loadError && (
        <div className="mt-4">
          <RetryNotice message={loadError} onRetry={load} />
        </div>
      )}

      {report && safety && (
        <div className="mt-4 space-y-3">
          {(safety.allergy_warnings.length > 0 || safety.interaction_warnings.length > 0) && (
            <div role="alert" className="rounded-2xl border-2 border-flag bg-[#fbeee8] px-5 py-4">
              <p className="font-mono text-[12px] font-bold uppercase tracking-[0.16em] text-flag">
                Safety check · review before confirming
              </p>
              <ul className="mt-2 space-y-1.5 text-[15px] font-medium text-ink">
                {safety.allergy_warnings.map((w, i) => (
                  <li key={`a${i}`}>
                    <span className="font-bold text-flag">⚠ Allergy:</span> {w.medication} · {w.message}
                  </li>
                ))}
                {safety.interaction_warnings.map((w, i) => (
                  <li key={`i${i}`}>
                    <span className="font-bold text-flag">
                      ⚠ Interaction ({w.severity}):
                    </span>{' '}
                    {w.drug_a} + {w.drug_b} · {w.description}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <p className="text-[13px] font-medium text-graphite">
            {safety.allergies_recorded.length > 0
              ? `Allergies on record: ${safety.allergies_recorded.join(', ')}.`
              : 'No allergies recorded for this patient. Add them on the patient page so prescriptions can be checked.'}{' '}
            Checks cover common drug classes only. The doctor decides.
          </p>
        </div>
      )}

      {!report ? (
        <div className="mt-8 border border-dashed border-rule px-8 py-14 text-center">
          <p className="font-display text-lg">No case sheet yet</p>
          <p className="mx-auto mt-2 max-w-sm text-sm text-graphite">
            Generate a structured case sheet from this consultation's transcript.
          </p>
          {generating && (
            <ProgressSteps
              steps={['Reading the transcript', 'Finding symptoms and medicines', 'Structuring the case sheet', 'Final checks']}
            />
          )}
          <div className="mx-auto mt-6 max-w-xs">
            <Button onClick={handleGenerate} loading={generating}>
              Generate Case Sheet
            </Button>
          </div>
        </div>
      ) : editing && draft ? (
        <div className="mt-8 rounded-2xl border border-rule/80 bg-white/90 shadow-[0_10px_30px_-22px_rgba(22,33,28,0.4)] overflow-hidden px-7 py-7">
          <div className="border-b border-rule py-3">
            <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-graphite">
              Chief Complaint
            </p>
            <div className="mt-1.5">
              <EditInput
                value={draft.chief_complaint?.text ?? ''}
                onChange={(v) =>
                  setDraft({ ...draft, chief_complaint: v ? field(v) : null })
                }
                placeholder="Chief complaint"
              />
            </div>
          </div>

          <div className="border-b border-rule py-3">
            <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-graphite">
              Symptoms
            </p>
            <div className="mt-2 space-y-2">
              {draft.symptoms.map((s, i) => (
                <div key={i} className="flex items-center gap-2">
                  <EditInput
                    value={s.text}
                    onChange={(v) => {
                      const next = [...draft.symptoms]
                      next[i] = field(v)
                      setDraft({ ...draft, symptoms: next })
                    }}
                  />
                  <button
                    onClick={() =>
                      setDraft({
                        ...draft,
                        symptoms: draft.symptoms.filter((_, idx) => idx !== i),
                      })
                    }
                    className="shrink-0 font-mono text-xs text-flag hover:opacity-70"
                  >
                    Remove
                  </button>
                </div>
              ))}
              <button
                onClick={() => setDraft({ ...draft, symptoms: [...draft.symptoms, field('')] })}
                className="font-mono text-xs text-seal hover:opacity-70"
              >
                + Add symptom
              </button>
            </div>
          </div>

          <div className="border-b border-rule py-3">
            <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-graphite">
              Diagnosis
            </p>
            <div className="mt-2 space-y-2">
              {draft.diagnosis.map((d, i) => (
                <div key={i} className="flex items-center gap-2">
                  <EditInput
                    value={d.text}
                    onChange={(v) => {
                      const next = [...draft.diagnosis]
                      next[i] = field(v)
                      setDraft({ ...draft, diagnosis: next })
                    }}
                  />
                  <button
                    onClick={() =>
                      setDraft({
                        ...draft,
                        diagnosis: draft.diagnosis.filter((_, idx) => idx !== i),
                      })
                    }
                    className="shrink-0 font-mono text-xs text-flag hover:opacity-70"
                  >
                    Remove
                  </button>
                </div>
              ))}
              <button
                onClick={() => setDraft({ ...draft, diagnosis: [...draft.diagnosis, field('')] })}
                className="font-mono text-xs text-seal hover:opacity-70"
              >
                + Add diagnosis
              </button>
            </div>
          </div>

          <div className="border-b border-rule py-3">
            <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-graphite">
              Family History
            </p>
            <div className="mt-2 space-y-2">
              {draft.family_history.map((h, i) => (
                <div key={i} className="flex items-center gap-2">
                  <EditInput
                    value={h.text}
                    onChange={(v) => {
                      const next = [...draft.family_history]
                      next[i] = field(v)
                      setDraft({ ...draft, family_history: next })
                    }}
                  />
                  <button
                    onClick={() =>
                      setDraft({
                        ...draft,
                        family_history: draft.family_history.filter((_, idx) => idx !== i),
                      })
                    }
                    className="shrink-0 font-mono text-xs text-flag hover:opacity-70"
                  >
                    Remove
                  </button>
                </div>
              ))}
              <button
                onClick={() =>
                  setDraft({ ...draft, family_history: [...draft.family_history, field('')] })
                }
                className="font-mono text-xs text-seal hover:opacity-70"
              >
                + Add family history
              </button>
            </div>
          </div>

          <div className="border-b border-rule py-4">
            <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-graphite">
              Medications
            </p>
            <div className="mt-3 space-y-4">
              {draft.medications.map((m, i) => (
                <div key={i} className="border border-rule px-4 py-3">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <EditInput
                      value={m.name.text}
                      placeholder="Medicine name"
                      onChange={(v) => {
                        const next = [...draft.medications]
                        next[i] = { ...next[i], name: field(v) }
                        setDraft({ ...draft, medications: next })
                      }}
                    />
                    <EditInput
                      value={m.dosage?.text ?? ''}
                      placeholder="Dosage"
                      onChange={(v) => {
                        const next = [...draft.medications]
                        next[i] = { ...next[i], dosage: v ? field(v) : null }
                        setDraft({ ...draft, medications: next })
                      }}
                    />
                    <EditInput
                      value={m.frequency?.text ?? ''}
                      placeholder="Frequency"
                      onChange={(v) => {
                        const next = [...draft.medications]
                        next[i] = { ...next[i], frequency: v ? field(v) : null }
                        setDraft({ ...draft, medications: next })
                      }}
                    />
                    <EditInput
                      value={m.duration?.text ?? ''}
                      placeholder="Duration"
                      onChange={(v) => {
                        const next = [...draft.medications]
                        next[i] = { ...next[i], duration: v ? field(v) : null }
                        setDraft({ ...draft, medications: next })
                      }}
                    />
                    <EditInput
                      value={m.instructions?.text ?? ''}
                      placeholder="Instructions"
                      onChange={(v) => {
                        const next = [...draft.medications]
                        next[i] = { ...next[i], instructions: v ? field(v) : null }
                        setDraft({ ...draft, medications: next })
                      }}
                    />
                  </div>
                  <button
                    onClick={() =>
                      setDraft({
                        ...draft,
                        medications: draft.medications.filter((_, idx) => idx !== i),
                      })
                    }
                    className="mt-3 font-mono text-xs text-flag hover:opacity-70"
                  >
                    Remove medication
                  </button>
                </div>
              ))}
              <button
                onClick={() =>
                  setDraft({ ...draft, medications: [...draft.medications, emptyMedication()] })
                }
                className="font-mono text-xs text-seal hover:opacity-70"
              >
                + Add medication
              </button>
            </div>
          </div>

          <div className="py-3">
            <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-graphite">
              Follow-up
            </p>
            <div className="mt-2 space-y-3">
              <EditInput
                value={draft.followup.duration?.text ?? ''}
                placeholder="Follow-up duration"
                onChange={(v) =>
                  setDraft({
                    ...draft,
                    followup: { ...draft.followup, duration: v ? field(v) : null },
                  })
                }
              />
              <EditInput
                value={draft.followup.instructions?.text ?? ''}
                placeholder="Follow-up instructions"
                onChange={(v) =>
                  setDraft({
                    ...draft,
                    followup: { ...draft.followup, instructions: v ? field(v) : null },
                  })
                }
              />
            </div>
          </div>

          <div className="mt-6 flex gap-3">
            <Button onClick={saveEdits} loading={saving}>
              Save changes
            </Button>
            <Button variant="quiet" onClick={cancelEditing}>
              Cancel
            </Button>
          </div>
        </div>
      ) : (
        <div className="mt-8 rounded-2xl border border-rule/80 bg-white/90 shadow-[0_10px_30px_-22px_rgba(22,33,28,0.4)] overflow-hidden px-7 py-7">
          {!report.confirmed && (
            <div
              className={`mb-3 rounded-xl border px-4 py-3 text-[14px] font-semibold ${
                fieldsNeedingReview(report) > 0
                  ? 'border-caution/60 bg-caution/10 text-ink'
                  : 'border-seal/40 bg-seal/10 text-ink'
              } ${savingQuick ? 'opacity-60' : ''}`}
            >
              {fieldsNeedingReview(report) > 0
                ? `${fieldsNeedingReview(report)} field${fieldsNeedingReview(report) === 1 ? '' : 's'} need a quick check. They are highlighted. `
                : 'Every field was read with high confidence. '}
              Click any text to correct it.
            </div>
          )}
          <ViewField
            label="Chief Complaint"
            field={report.chief_complaint}
            editable={!report.confirmed}
            onSave={(v) => quickSave((r) => { r.chief_complaint = v ? field(v) : null })}
          />

          {report.symptoms.length > 0 && (
            <div className="border-b border-rule py-3">
              <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-graphite">
                Symptoms
              </p>
              <div className="mt-2 space-y-2">
                {report.symptoms.map((s, i) => (
                  <div key={i} className="flex items-baseline gap-2">
                    <p className="text-[15px] text-ink"><QuickText f={s} editable={!report.confirmed} onSave={(v) => quickSave((r) => { if (v) r.symptoms[i] = field(v); else r.symptoms.splice(i, 1) })} /></p>
                    <span
                      className={`font-mono text-[10px] uppercase ${CONFIDENCE_COLOR[confidenceLevel(s.confidence)]}`}
                    >
                      {Math.round(s.confidence * 100)}%
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {report.diagnosis.length > 0 && (
            <div className="border-b border-rule py-3">
              <div className="mb-2 flex items-center justify-between">
                <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-graphite">
                  Diagnosis
                </p>
                {report.icd_codes.length === 0 && (
                  <button
                    onClick={handleGenerateIcd}
                    disabled={codingIcd}
                    className="font-mono text-[10px] uppercase tracking-[0.12em] text-seal hover:opacity-70 disabled:opacity-50"
                  >
                    {codingIcd ? 'Coding…' : '+ Generate ICD Codes'}
                  </button>
                )}
              </div>
              <div className="space-y-3">
                {report.diagnosis.map((d, i) => {
                  const icd = report.icd_codes.find((c) => c.diagnosis_text === d.text)
                  return (
                    <div key={i}>
                      <div className="flex items-baseline gap-2">
                        <p className="text-[15px] text-ink"><QuickText f={d} editable={!report.confirmed} onSave={(v) => quickSave((r) => { if (v) r.diagnosis[i] = field(v); else r.diagnosis.splice(i, 1) })} /></p>
                        <span
                          className={`font-mono text-[10px] uppercase ${CONFIDENCE_COLOR[confidenceLevel(d.confidence)]}`}
                        >
                          {Math.round(d.confidence * 100)}%
                        </span>
                      </div>
                      {icd && (
                        <div className="mt-1.5 flex items-center gap-2">
                          <span className="font-mono text-xs text-graphite">
                            {icd.system} {icd.code} — {icd.display}
                          </span>
                          <Chip tone={icd.verified ? 'seal' : 'caution'}>
                            {icd.verified ? 'Verified' : 'AI-suggested'}
                          </Chip>
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            </div>
          )}

          {report.family_history.length > 0 && (
            <div className="border-b border-rule py-3">
              <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-graphite">
                Family History
              </p>
              <div className="mt-2 space-y-2">
                {report.family_history.map((h, i) => (
                  <div key={i} className="flex items-baseline gap-2">
                    <p className="text-[15px] text-ink"><QuickText f={h} editable={!report.confirmed} onSave={(v) => quickSave((r) => { if (v) r.family_history[i] = field(v); else r.family_history.splice(i, 1) })} /></p>
                    <span
                      className={`font-mono text-[10px] uppercase ${CONFIDENCE_COLOR[confidenceLevel(h.confidence)]}`}
                    >
                      {Math.round(h.confidence * 100)}%
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {report.medications.length > 0 && (
            <div className="border-b border-rule py-4">
              <div className="mb-2 flex items-center justify-between">
                <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-graphite">
                  Medications
                </p>
                {report.medications.length > 1 && (
                  <button
                    onClick={handleCheckInteractions}
                    disabled={checkingInteractions}
                    className="font-mono text-[10px] uppercase tracking-[0.12em] text-seal hover:opacity-70 disabled:opacity-50"
                  >
                    {checkingInteractions ? 'Checking…' : '+ Check Interactions'}
                  </button>
                )}
              </div>

              <div className="mt-3 space-y-4">
                {report.medications.map((m, i) => (
                  <div key={i} className="border border-rule px-4 py-3">
                    <p className="font-medium text-ink">
                      <QuickText
                        f={m.name}
                        editable={!report.confirmed}
                        onSave={(v) => { if (v) quickSave((r) => { r.medications[i].name = field(v) }) }}
                      />
                    </p>
                    <p className="mt-1 flex flex-wrap items-baseline gap-x-3 gap-y-1 text-sm text-graphite">
                      {(['dosage', 'frequency', 'duration', 'instructions'] as const).map((k) => (
                        <QuickText
                          key={k}
                          f={m[k]}
                          editable={!report.confirmed}
                          onSave={(v) => quickSave((r) => { r.medications[i][k] = v ? field(v) : null })}
                        />
                      ))}
                    </p>
                  </div>
                ))}
              </div>

              {report.interaction_warnings.length > 0 && (
                <div className="mt-4 space-y-2">
                  {report.interaction_warnings.map((w, i) => (
                    <div
                      key={i}
                      className={`border-l-2 px-4 py-3 ${
                        w.severity === 'high'
                          ? 'border-flag bg-flag/5'
                          : 'border-caution bg-caution/5'
                      }`}
                    >
                      <div className="flex items-center gap-2">
                        <Chip tone={w.severity === 'high' ? 'flag' : 'caution'}>
                          {w.severity === 'high' ? 'High risk' : 'Moderate risk'}
                        </Chip>
                        <span className="font-mono text-xs text-ink">
                          {w.drug_a} + {w.drug_b}
                        </span>
                      </div>
                      <p className="mt-1.5 text-sm text-graphite">{w.description}</p>
                    </div>
                  ))}
                </div>
              )}

              {interactionsChecked && report.interaction_warnings.length === 0 && (
                <p className="mt-3 font-mono text-[10px] uppercase tracking-[0.14em] text-seal">
                  No known interactions found in the curated table
                </p>
              )}
            </div>
          )}

          <div className="py-3">
            <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-graphite">
              Follow-up
            </p>
            <ViewField label="Duration" field={report.followup.duration} editable={!report.confirmed} onSave={(v) => quickSave((r) => { r.followup.duration = v ? field(v) : null })} />
            <ViewField label="Instructions" field={report.followup.instructions} editable={!report.confirmed} onSave={(v) => quickSave((r) => { r.followup.instructions = v ? field(v) : null })} />
          </div>

          <div className="mt-6 flex flex-wrap items-center gap-3">
            {!report.confirmed ? (
              <div data-shortcut="confirm">
                <Button onClick={() => handleConfirm()} loading={confirming}>
                  Confirm Case Sheet
                </Button>
              </div>
            ) : (
              <div className="w-full">
                <span className="inline-block border border-seal px-4 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-seal">
                  Confirmed
                </span>
                {report.delivery && (
                  <p className="mt-3 text-[13px] text-graphite" role="status">
                    {report.delivery.status === 'sent' && `Case sheet emailed to ${report.delivery.to}.`}
                    {report.delivery.status === 'skipped' && 'Not emailed: no patient email on file.'}
                    {report.delivery.status === 'failed' && (
                      <>
                        <span className="text-flag">Could not email {report.delivery.to}.</span>{' '}
                        <button
                          type="button"
                          onClick={handleResend}
                          disabled={resending}
                          className="underline underline-offset-2 hover:text-ink"
                        >
                          {resending ? 'Sending...' : 'Try again'}
                        </button>
                      </>
                    )}
                  </p>
                )}
                <ul className="mt-4 divide-y divide-rule border border-rule bg-white/80" aria-label="Actions for this case sheet">
                  {[
                    { label: 'View Patient Card', hint: 'Plain-language summary for the patient', onClick: () => navigate(`/app/sessions/${sessionId}/card`) },
                    { label: 'Referral Summary', hint: 'Letter for a specialist', onClick: () => navigate(`/app/sessions/${sessionId}/referral`) },
                    { label: 'Print prescription', hint: 'Opens a printable PDF with your registration number', onClick: handlePrescriptionPdf },
                    { label: 'Send prescription', hint: 'Email the PDF to the patient, WhatsApp note if a phone is on file', onClick: handleSendPrescription },
                    { label: 'Export PDF', hint: 'Full case sheet as a PDF', onClick: handleExportPdf },
                    { label: 'Export FHIR', hint: 'Structured record for other health systems', onClick: handleExportFhir },
                  ].map((a) => (
                    <li key={a.label}>
                      <button
                        onClick={a.onClick}
                        className="flex w-full items-center justify-between gap-4 px-5 py-3.5 text-left transition-colors hover:bg-wash"
                      >
                        <span>
                          <span className="block font-mono text-[12px] uppercase tracking-[0.14em] text-ink">{a.label}</span>
                          <span className="block text-[13px] text-graphite">{a.hint}</span>
                        </span>
                        <span aria-hidden="true" className="text-graphite">&rarr;</span>
                      </button>
                    </li>
                  ))}
                </ul>
                {rxMsg && <p className="mt-3 text-[14px] text-graphite" role="status">{rxMsg}</p>}
              </div>
            )}
          </div>
        </div>
      )}
    </AppLayout>
  )
}