import { useEffect, useState } from 'react'

/** A grey shimmering block. Size it with className (h-*, w-*). */
export function Skeleton({ className = '' }: { className?: string }) {
  return <div aria-hidden="true" className={`mb-skeleton ${className}`} />
}

/** Placeholder rows shown while a list or page is loading. */
export function LoadingBlock({
  rows = 4,
  label = 'Loading',
}: {
  rows?: number
  label?: string
}) {
  return (
    <div role="status" aria-live="polite" className="mt-6 space-y-4 px-1 py-2">
      <span className="sr-only">{label}…</span>
      <Skeleton className="h-6 w-1/3" />
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="flex items-center gap-4">
          <Skeleton className="h-11 w-11 shrink-0 !rounded-full" />
          <div className="flex-1 space-y-2">
            <Skeleton className="h-4 w-2/5" />
            <Skeleton className="h-3 w-4/5" />
          </div>
        </div>
      ))}
    </div>
  )
}

/** Friendly "nothing here yet" panel, with an optional call to action. */
export function EmptyState({
  title,
  body,
  action,
}: {
  title: string
  body?: string
  action?: React.ReactNode
}) {
  return (
    <div className="px-6 py-14 text-center">
      <p className="font-display text-xl font-bold text-ink">{title}</p>
      {body && <p className="mx-auto mt-2 max-w-sm text-[15px] text-graphite">{body}</p>}
      {action && <div className="mt-5 flex justify-center">{action}</div>}
    </div>
  )
}

/** Error message with a "Try again" button. */
export function RetryNotice({
  message,
  onRetry,
}: {
  message: string
  onRetry: () => void
}) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-flag/40 bg-flag/5 px-4 py-3"
    >
      <p className="text-[15px] font-medium text-flag">{message}</p>
      <button
        type="button"
        onClick={onRetry}
        className="rounded-lg border border-flag px-4 py-1.5 font-mono text-[12px] font-semibold uppercase tracking-[0.1em] text-flag hover:bg-flag hover:text-paper"
      >
        Try again
      </button>
    </div>
  )
}

/**
 * Step-by-step progress for a long-running job. The server does the work in
 * one call and does not report its stages, so the steps advance on a timer
 * (about every `secondsPerStep`) and the last step stays active until the
 * job actually finishes.
 */
export function ProgressSteps({
  steps,
  secondsPerStep = 3,
}: {
  steps: string[]
  secondsPerStep?: number
}) {
  const [active, setActive] = useState(0)

  useEffect(() => {
    const t = window.setInterval(
      () => setActive((a) => Math.min(a + 1, steps.length - 1)),
      secondsPerStep * 1000,
    )
    return () => window.clearInterval(t)
  }, [steps.length, secondsPerStep])

  return (
    <ol role="status" aria-live="polite" className="mx-auto mt-6 max-w-sm space-y-3 text-left">
      {steps.map((s, i) => {
        const done = i < active
        const current = i === active
        return (
          <li key={s} className="flex items-center gap-3">
            <span
              className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-[12px] font-bold ${
                done
                  ? 'border-seal bg-seal text-paper'
                  : current
                    ? 'animate-pulse border-seal text-seal'
                    : 'border-rule text-graphite'
              }`}
            >
              {done ? '✓' : i + 1}
            </span>
            <span
              className={`text-[15px] ${
                current ? 'font-bold text-ink' : done ? 'font-medium text-graphite' : 'text-graphite'
              }`}
            >
              {s}
              {current ? '…' : ''}
            </span>
          </li>
        )
      })}
    </ol>
  )
}
