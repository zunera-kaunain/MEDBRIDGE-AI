import { useEffect, useState } from 'react'

import { api } from '../lib/api'

interface Stats {
  consults_total: number
  consults_this_week: number
  minutes_saved: number
  minutes_saved_this_week: number
  assumed_minutes_per_consult: number
}

function hm(mins: number) {
  if (mins < 60) return `${mins} min`
  const h = Math.floor(mins / 60)
  const m = mins % 60
  return m ? `${h} h ${m} min` : `${h} h`
}

/** Consultations documented and estimated time saved. Hidden until there is data. */
export function TimeSaved() {
  const [s, setS] = useState<Stats | null>(null)

  useEffect(() => {
    api<Stats>('/api/doctor/stats').then(setS).catch(() => setS(null))
  }, [])

  if (!s || s.consults_total === 0) return null

  const tile = (label: string, value: string) => (
    <div className="border border-rule bg-white/70 px-5 py-4">
      <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-graphite">{label}</p>
      <p className="mt-1 font-display text-2xl font-bold text-ink">{value}</p>
    </div>
  )

  return (
    <section className="mb-8" aria-label="Time saved">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {tile('Consults this week', String(s.consults_this_week))}
        {tile('Time saved this week', hm(s.minutes_saved_this_week))}
        {tile('Consults documented', String(s.consults_total))}
        {tile('Time saved in total', hm(s.minutes_saved))}
      </div>
      <p className="mt-2 text-[13px] text-graphite">
        Estimate: {s.assumed_minutes_per_consult} minutes of writing saved per confirmed case sheet.
      </p>
    </section>
  )
}
