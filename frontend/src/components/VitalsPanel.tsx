import { useCallback, useEffect, useState, type FormEvent } from 'react'

import { api } from '../lib/api'
import { Button, ErrorNotice } from './ui'
import { LoadingBlock } from './states'

interface Vitals {
  id: string
  systolic: number | null
  diastolic: number | null
  temperature_c: number | null
  pulse: number | null
  weight_kg: number | null
  sugar_mgdl: number | null
  sugar_type: string | null
  recorded_at: string
}

type Metric = 'bp' | 'pulse' | 'temp' | 'weight' | 'sugar'
const METRICS: { key: Metric; label: string; unit: string }[] = [
  { key: 'bp', label: 'Blood pressure', unit: 'mmHg' },
  { key: 'pulse', label: 'Pulse', unit: 'bpm' },
  { key: 'temp', label: 'Temperature', unit: '°C' },
  { key: 'weight', label: 'Weight', unit: 'kg' },
  { key: 'sugar', label: 'Sugar', unit: 'mg/dL' },
]

function parseDate(s: string) {
  return new Date(/Z|[+-]\d\d:?\d\d$/.test(s) ? s : s + 'Z')
}
function fmtDate(s: string) {
  return parseDate(s).toLocaleDateString('en-IN', { day: '2-digit', month: 'short' })
}

function series(rows: Vitals[], m: Metric): { t: string; a: number; b?: number }[] {
  const out: { t: string; a: number; b?: number }[] = []
  for (const r of rows) {
    if (m === 'bp' && r.systolic != null && r.diastolic != null) out.push({ t: r.recorded_at, a: r.systolic, b: r.diastolic })
    if (m === 'pulse' && r.pulse != null) out.push({ t: r.recorded_at, a: r.pulse })
    if (m === 'temp' && r.temperature_c != null) out.push({ t: r.recorded_at, a: r.temperature_c })
    if (m === 'weight' && r.weight_kg != null) out.push({ t: r.recorded_at, a: r.weight_kg })
    if (m === 'sugar' && r.sugar_mgdl != null) out.push({ t: r.recorded_at, a: r.sugar_mgdl })
  }
  return out
}

function Chart({ points, unit }: { points: { t: string; a: number; b?: number }[]; unit: string }) {
  if (points.length < 2) {
    return <p className="py-6 text-[14px] text-graphite">Add at least two readings to see a trend.</p>
  }
  const W = 600, H = 180, P = 28
  const vals = points.flatMap((p) => (p.b != null ? [p.a, p.b] : [p.a]))
  const lo = Math.min(...vals), hi = Math.max(...vals)
  const span = hi - lo || 1
  const x = (i: number) => P + (i * (W - 2 * P)) / (points.length - 1)
  const y = (v: number) => H - P - ((v - lo) / span) * (H - 2 * P)
  const line = (get: (p: (typeof points)[number]) => number) =>
    points.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(get(p)).toFixed(1)}`).join(' ')
  const hasB = points[0].b != null
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`Trend in ${unit}`}>
      <line x1={P} y1={H - P} x2={W - P} y2={H - P} stroke="currentColor" className="text-rule" />
      <text x={4} y={y(hi) + 4} className="fill-graphite" fontSize="11">{hi}</text>
      <text x={4} y={y(lo) + 4} className="fill-graphite" fontSize="11">{lo}</text>
      <path d={line((p) => p.a)} fill="none" stroke="#0f5c4a" strokeWidth="2.5" />
      {hasB && <path d={line((p) => p.b as number)} fill="none" stroke="#6b7268" strokeWidth="2.5" strokeDasharray="5 4" />}
      {points.map((p, i) => (
        <g key={i}>
          <circle cx={x(i)} cy={y(p.a)} r="4" fill="#0f5c4a" />
          {hasB && <circle cx={x(i)} cy={y(p.b as number)} r="4" fill="#6b7268" />}
          <text x={x(i)} y={H - 8} textAnchor="middle" className="fill-graphite" fontSize="10">{fmtDate(p.t)}</text>
        </g>
      ))}
    </svg>
  )
}

const input = 'w-full border border-rule bg-white px-3 py-2 text-[15px] text-ink focus:border-seal focus:outline-none'

export function VitalsPanel({ patientId }: { patientId: string }) {
  const [rows, setRows] = useState<Vitals[] | null>(null)
  const [error, setError] = useState('')
  const [metric, setMetric] = useState<Metric>('bp')
  const [f, setF] = useState({ sys: '', dia: '', temp: '', tempUnit: 'C', pulse: '', weight: '', sugar: '', sugarType: '' })
  const [saving, setSaving] = useState(false)

  const load = useCallback(async () => {
    try {
      setRows(await api<Vitals[]>(`/api/patients/${patientId}/vitals`))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load vitals')
    }
  }, [patientId])
  useEffect(() => { load() }, [load])

  const set = (k: keyof typeof f, v: string) => setF((p) => ({ ...p, [k]: v }))
  const num = (s: string) => (s.trim() === '' ? null : Number(s))

  async function save(e: FormEvent) {
    e.preventDefault()
    setError('')
    setSaving(true)
    try {
      let temp = num(f.temp)
      if (temp != null && f.tempUnit === 'F') temp = Math.round(((temp - 32) * 5) / 9 * 10) / 10
      await api(`/api/patients/${patientId}/vitals`, {
        method: 'POST',
        body: {
          systolic: num(f.sys), diastolic: num(f.dia), temperature_c: temp,
          pulse: num(f.pulse), weight_kg: num(f.weight), sugar_mgdl: num(f.sugar),
          sugar_type: f.sugar && f.sugarType ? f.sugarType : null,
        },
      })
      setF({ sys: '', dia: '', temp: '', tempUnit: f.tempUnit, pulse: '', weight: '', sugar: '', sugarType: '' })
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save')
    } finally {
      setSaving(false)
    }
  }

  async function remove(id: string) {
    try {
      await api(`/api/patients/${patientId}/vitals/${id}`, { method: 'DELETE' })
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not delete')
    }
  }

  const m = METRICS.find((x) => x.key === metric)!
  const label = 'block font-mono text-[10px] uppercase tracking-[0.14em] text-graphite mb-1'

  return (
    <section className="mt-8 border border-rule bg-white/80" aria-label="Vitals">
      <div className="border-b border-rule bg-wash px-6 py-3">
        <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-graphite">Vitals</p>
      </div>
      <div className="px-6 py-5">
        <form onSubmit={save} className="grid grid-cols-2 gap-3 md:grid-cols-6">
          <div className="col-span-2">
            <span className={label}>Blood pressure</span>
            <div className="flex items-center gap-2">
              <input aria-label="Upper blood pressure" className={input} inputMode="numeric" placeholder="120" value={f.sys} onChange={(e) => set('sys', e.target.value)} />
              <span>/</span>
              <input aria-label="Lower blood pressure" className={input} inputMode="numeric" placeholder="80" value={f.dia} onChange={(e) => set('dia', e.target.value)} />
            </div>
          </div>
          <div>
            <label className={label} htmlFor="v-temp">Temp</label>
            <div className="flex gap-1">
              <input id="v-temp" className={input} inputMode="decimal" placeholder={f.tempUnit === 'C' ? '37.0' : '98.6'} value={f.temp} onChange={(e) => set('temp', e.target.value)} />
              <select aria-label="Temperature unit" className="border border-rule bg-white px-1 text-[14px]" value={f.tempUnit} onChange={(e) => set('tempUnit', e.target.value)}>
                <option value="C">°C</option>
                <option value="F">°F</option>
              </select>
            </div>
          </div>
          <div>
            <label className={label} htmlFor="v-pulse">Pulse</label>
            <input id="v-pulse" className={input} inputMode="numeric" placeholder="bpm" value={f.pulse} onChange={(e) => set('pulse', e.target.value)} />
          </div>
          <div>
            <label className={label} htmlFor="v-wt">Weight</label>
            <input id="v-wt" className={input} inputMode="decimal" placeholder="kg" value={f.weight} onChange={(e) => set('weight', e.target.value)} />
          </div>
          <div>
            <label className={label} htmlFor="v-sugar">Sugar</label>
            <div className="flex gap-1">
              <input id="v-sugar" className={input} inputMode="numeric" placeholder="mg/dL" value={f.sugar} onChange={(e) => set('sugar', e.target.value)} />
              <select aria-label="Sugar type" className="border border-rule bg-white px-1 text-[14px]" value={f.sugarType} onChange={(e) => set('sugarType', e.target.value)}>
                <option value="">type</option>
                <option value="fasting">Fasting</option>
                <option value="random">Random</option>
                <option value="post-meal">Post-meal</option>
              </select>
            </div>
          </div>
          <div className="col-span-2 md:col-span-6">
            <Button type="submit" loading={saving}>Save readings</Button>
          </div>
        </form>

        {error && <div className="mt-3"><ErrorNotice message={error} /></div>}

        {rows === null ? (
          <LoadingBlock label="Loading vitals" />
        ) : rows.length === 0 ? (
          <p className="mt-5 text-[14px] text-graphite">No readings yet. Enter today's values above.</p>
        ) : (
          <>
            <div className="mt-6 flex flex-wrap gap-2" role="tablist" aria-label="Choose a reading">
              {METRICS.map((x) => (
                <button
                  key={x.key}
                  role="tab"
                  aria-selected={metric === x.key}
                  onClick={() => setMetric(x.key)}
                  className={`border px-3 py-1.5 font-mono text-[11px] uppercase tracking-[0.12em] ${
                    metric === x.key ? 'border-seal bg-seal text-paper' : 'border-rule text-graphite hover:bg-wash'
                  }`}
                >
                  {x.label}
                </button>
              ))}
            </div>
            <p className="mt-3 text-[13px] text-graphite">
              {m.label} ({m.unit}){metric === 'bp' && ' — solid: upper, dashed: lower'}
            </p>
            <Chart points={series(rows, metric)} unit={m.unit} />

            <div className="mt-4 overflow-x-auto">
              <table className="w-full min-w-[520px] text-left text-[14px]">
                <thead>
                  <tr className="font-mono text-[10px] uppercase tracking-[0.14em] text-graphite">
                    <th className="py-2 pr-3">Date</th><th className="pr-3">BP</th><th className="pr-3">Temp</th>
                    <th className="pr-3">Pulse</th><th className="pr-3">Wt</th><th className="pr-3">Sugar</th><th />
                  </tr>
                </thead>
                <tbody>
                  {[...rows].reverse().slice(0, 10).map((r) => (
                    <tr key={r.id} className="border-t border-rule">
                      <td className="py-2 pr-3">{fmtDate(r.recorded_at)}</td>
                      <td className="pr-3">{r.systolic != null ? `${r.systolic}/${r.diastolic}` : '-'}</td>
                      <td className="pr-3">{r.temperature_c ?? '-'}</td>
                      <td className="pr-3">{r.pulse ?? '-'}</td>
                      <td className="pr-3">{r.weight_kg ?? '-'}</td>
                      <td className="pr-3">{r.sugar_mgdl != null ? `${r.sugar_mgdl}${r.sugar_type ? ` (${r.sugar_type})` : ''}` : '-'}</td>
                      <td className="text-right">
                        <button onClick={() => remove(r.id)} className="font-mono text-[10px] uppercase tracking-[0.12em] text-flag hover:underline" aria-label="Delete this entry">
                          Delete
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </section>
  )
}
