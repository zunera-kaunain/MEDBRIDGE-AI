import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Modal } from './Modal'

const KEYS: [string, string][] = [
  ['Alt + R', 'Start / stop recording'],
  ['Alt + C', 'Confirm the case sheet'],
  ['Alt + N', 'Next patient (back to Today)'],
  ['?', 'Show this list'],
]

function typing(el: EventTarget | null) {
  const t = el as HTMLElement | null
  if (!t) return false
  return t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable
}

function clickTarget(name: string) {
  const btn = document.querySelector<HTMLButtonElement>(`[data-shortcut="${name}"] button`)
  if (btn && !btn.disabled) btn.click()
}

export function Shortcuts() {
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.altKey && !e.ctrlKey && !e.metaKey) {
        const k = e.key.toLowerCase()
        if (k === 'r') { e.preventDefault(); clickTarget('record') }
        else if (k === 'c') { e.preventDefault(); clickTarget('confirm') }
        else if (k === 'n') { e.preventDefault(); navigate('/app') }
        return
      }
      if (e.key === '?' && !typing(e.target)) {
        e.preventDefault()
        setOpen((o) => !o)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [navigate])

  if (!open) return null
  return (
    <Modal title="Keyboard shortcuts" onClose={() => setOpen(false)}>
      <ul className="divide-y divide-rule">
        {KEYS.map(([k, d]) => (
          <li key={k} className="flex items-center justify-between py-3">
            <span className="text-[15px] text-ink">{d}</span>
            <kbd className="border border-rule bg-wash px-2 py-1 font-mono text-[12px] text-ink">{k}</kbd>
          </li>
        ))}
      </ul>
    </Modal>
  )
}
