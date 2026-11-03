import { useState } from 'react'

import { Modal } from './Modal'
import { Button } from './ui'

const KEY = 'medbridge_tour_done'

const STEPS = [
  { title: 'Welcome to MedBridge AI', body: 'Register or pick a patient, record the consultation in any supported language, and get a structured case sheet to review.' },
  { title: 'Waiting now', body: 'Patients registered by the front desk appear at the top of Today. Open one to see a short brief before you start.' },
  { title: 'Record and review', body: 'Ask for consent, record, then generate the case sheet. Orange fields need a quick look. Click any text to correct it.' },
  { title: 'Confirm and send', body: 'Confirming locks the record. Then print or send the prescription and the plain-language patient card.' },
  { title: 'Work faster', body: 'Alt+R starts or stops recording, Alt+C confirms, Alt+N goes to the next patient. Press ? any time to see these.' },
]

function seen() {
  try { return localStorage.getItem(KEY) === '1' } catch { return false }
}

/** Shown once per browser to a doctor who has not seen it. */
export function OnboardingTour() {
  const [open, setOpen] = useState(() => !seen())
  const [i, setI] = useState(0)

  function finish() {
    try { localStorage.setItem(KEY, '1') } catch { /* ignore */ }
    setOpen(false)
  }

  if (!open) return null
  const step = STEPS[i]
  const last = i === STEPS.length - 1
  return (
    <Modal title={step.title} onClose={finish}>
      <p className="text-[16px] leading-relaxed text-ink">{step.body}</p>
      <div className="mt-6 flex items-center justify-between">
        <span className="font-mono text-[11px] text-graphite">
          {i + 1} / {STEPS.length}
        </span>
        <div className="flex gap-3">
          <button onClick={finish} className="font-mono text-[11px] uppercase tracking-[0.14em] text-graphite hover:text-ink">
            Skip
          </button>
          <Button onClick={() => (last ? finish() : setI(i + 1))}>{last ? 'Got it' : 'Next'}</Button>
        </div>
      </div>
    </Modal>
  )
}
