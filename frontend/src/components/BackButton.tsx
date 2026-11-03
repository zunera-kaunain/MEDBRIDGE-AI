import { useNavigate } from 'react-router-dom'

/** Shared look for every "Back" button, so they are easy to see and hit. */
export const BACK_CLASS =
  'inline-flex w-fit items-center gap-2 rounded-xl border border-rule bg-white/80 px-4 py-2.5 ' +
  'font-mono text-[13px] font-semibold uppercase tracking-[0.12em] text-ink shadow-sm ' +
  'transition-all hover:-translate-y-px hover:border-seal hover:bg-white hover:text-seal'

export function BackArrow() {
  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.4"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M19 12H5M11 6l-6 6 6 6" />
    </svg>
  )
}

/**
 * "Back" button. Goes to the previous page, or to `fallback` when there
 * is no previous page (for example the page was opened from a bookmark or
 * a pasted link).
 */
export function BackButton({
  fallback = '/',
  className = '',
}: {
  fallback?: string
  className?: string
}) {
  const navigate = useNavigate()

  function goBack() {
    const idx = (window.history.state as { idx?: number } | null)?.idx ?? 0
    if (idx > 0) navigate(-1)
    else navigate(fallback)
  }

  return (
    <button
      type="button"
      onClick={goBack}
      className={`${BACK_CLASS} ${className.replace(/\bblock\b/, '')}`}
    >
      <BackArrow />
      Back
    </button>
  )
}
