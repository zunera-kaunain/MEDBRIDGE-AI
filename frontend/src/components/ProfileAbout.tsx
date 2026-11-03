import { useRef, useState } from 'react'

import { api } from '../lib/api'

const MAX_BIO = 600

export function initialsOf(name: string) {
  return (
    name
      .split(' ')
      .filter(Boolean)
      .slice(0, 2)
      .map((p) => p[0]?.toUpperCase())
      .join('') || '—'
  )
}

/** Round avatar: the uploaded picture, or the person's initials. */
export function Avatar({
  src,
  name,
  className = 'h-20 w-20 text-2xl',
}: {
  src?: string | null
  name: string
  className?: string
}) {
  if (src) {
    return (
      <img
        src={src}
        alt={`${name}'s profile picture`}
        className={`shrink-0 rounded-full border-2 border-white object-cover shadow ${className}`}
      />
    )
  }
  return (
    <div
      className={`flex shrink-0 items-center justify-center rounded-full bg-seal font-display font-bold text-paper ${className}`}
    >
      {initialsOf(name)}
    </div>
  )
}

/** Centre-crop to a 256px square and re-encode as JPEG so uploads stay tiny. */
async function shrinkImage(file: File): Promise<string> {
  const url = URL.createObjectURL(file)
  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const i = new Image()
      i.onload = () => resolve(i)
      i.onerror = () => reject(new Error('That file could not be read as an image'))
      i.src = url
    })
    const side = Math.min(img.width, img.height)
    const canvas = document.createElement('canvas')
    canvas.width = canvas.height = 256
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('Your browser could not process the image')
    ctx.drawImage(img, (img.width - side) / 2, (img.height - side) / 2, side, side, 0, 0, 256, 256)
    return canvas.toDataURL('image/jpeg', 0.85)
  } finally {
    URL.revokeObjectURL(url)
  }
}

/**
 * Editable profile picture + free-text bio. The bio is whatever the person
 * wants to write; the suggestion chips just drop in starter sentences.
 */
export function ProfileAbout<T>({
  role,
  endpoint,
  name,
  avatar,
  bio,
  suggestions,
  onSaved,
}: {
  role: 'doctor' | 'receptionist'
  endpoint: string
  name: string
  avatar: string | null | undefined
  bio: string | null | undefined
  suggestions: string[]
  onSaved: (updated: T) => void
}) {
  const [pic, setPic] = useState<string | null>(avatar ?? null)
  const [text, setText] = useState(bio ?? '')
  const [saving, setSaving] = useState(false)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)

  async function pick(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (!f) return
    if (!f.type.startsWith('image/')) {
      setMsg({ ok: false, text: 'Please choose an image file (JPG or PNG).' })
      return
    }
    try {
      setPic(await shrinkImage(f))
      setMsg(null)
    } catch (err) {
      setMsg({ ok: false, text: err instanceof Error ? err.message : 'Could not use that image' })
    }
  }

  function addSuggestion(s: string) {
    setText((t) => {
      const next = t.trim() ? `${t.trim()} ${s}` : s
      return next.slice(0, MAX_BIO)
    })
  }

  async function save() {
    setSaving(true)
    setMsg(null)
    try {
      const updated = await api<T>(endpoint, {
        method: 'PATCH',
        body: { bio: text.trim(), avatar: pic ?? '' },
        role,
      })
      onSaved(updated)
      setMsg({ ok: true, text: 'Saved.' })
    } catch (err) {
      setMsg({ ok: false, text: err instanceof Error ? err.message : 'Could not save' })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="mt-6 overflow-hidden rounded-2xl border border-rule/80 bg-white/90 shadow-[0_10px_30px_-22px_rgba(22,33,28,0.4)]">
      <div className="border-b border-rule bg-wash px-6 py-3">
        <p className="font-mono text-[12px] font-semibold uppercase tracking-[0.16em] text-ink">
          Photo &amp; bio
        </p>
      </div>
      <div className="grid gap-6 px-6 py-6 md:grid-cols-[auto_1fr]">
        <div className="flex flex-col items-center gap-3">
          <Avatar src={pic} name={name} className="h-28 w-28 text-4xl" />
          <input ref={fileRef} type="file" accept="image/*" onChange={pick} className="hidden" />
          <button
            type="button"
            onClick={() => fileRef.current?.click()}
            className="rounded-xl border border-seal px-4 py-2 font-mono text-[12px] font-semibold uppercase tracking-[0.1em] text-seal hover:bg-seal hover:text-paper"
          >
            {pic ? 'Change photo' : 'Add photo'}
          </button>
          {pic && (
            <button
              type="button"
              onClick={() => setPic(null)}
              className="font-mono text-[11px] font-semibold uppercase tracking-[0.1em] text-flag hover:underline"
            >
              Remove photo
            </button>
          )}
        </div>

        <div>
          <label htmlFor={`bio-${role}`} className="font-mono text-[11px] font-semibold uppercase tracking-[0.14em] text-graphite">
            About you
          </label>
          <textarea
            id={`bio-${role}`}
            value={text}
            maxLength={MAX_BIO}
            rows={5}
            onChange={(e) => setText(e.target.value)}
            placeholder="Write anything you like — it shows on your profile."
            className="mt-2 w-full rounded-xl border border-rule bg-white p-3 text-[15px] outline-none focus:border-seal"
          />
          <p className="mt-1 text-right font-mono text-[11px] text-graphite">
            {text.length}/{MAX_BIO}
          </p>

          <p className="mt-2 font-mono text-[11px] font-semibold uppercase tracking-[0.14em] text-graphite">
            Need ideas? Tap to add
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            {suggestions.map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => addSuggestion(s)}
                className="rounded-full border border-rule bg-wash px-3 py-1.5 text-left text-[13px] font-medium text-ink hover:border-seal hover:bg-white"
              >
                + {s}
              </button>
            ))}
          </div>

          <div className="mt-5 flex items-center gap-4">
            <button
              type="button"
              onClick={save}
              disabled={saving}
              className="rounded-xl bg-gradient-to-b from-[#14705b] to-seal px-6 py-2.5 font-mono text-[12px] font-semibold uppercase tracking-[0.1em] text-paper disabled:opacity-60"
            >
              {saving ? 'Saving…' : 'Save'}
            </button>
            {msg && (
              <p className={`text-sm font-semibold ${msg.ok ? 'text-seal' : 'text-flag'}`} role="status">
                {msg.text}
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
