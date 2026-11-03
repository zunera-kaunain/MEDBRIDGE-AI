import { useEffect, useState } from 'react'

import { api } from '../lib/api'

/** Quiet while all is well; shows a banner if the server or database stops answering. */
export function ServerStatus() {
  const [problem, setProblem] = useState('')

  useEffect(() => {
    let alive = true
    async function check() {
      if (document.hidden) return
      try {
        const h = await api<{ status: string; database: string }>('/api/health', { auth: false })
        if (alive) setProblem(h.database === 'ok' ? '' : 'The database is not responding. Your latest changes may not save.')
      } catch {
        if (alive) setProblem("Can't reach the server. Check your connection; this page will recover on its own.")
      }
    }
    check()
    const t = window.setInterval(check, 30000)
    return () => {
      alive = false
      window.clearInterval(t)
    }
  }, [])

  if (!problem) return null
  return (
    <div role="alert" className="border-b border-flag bg-flag/10 px-4 py-2 text-center text-[14px] text-flag">
      {problem}
    </div>
  )
}
