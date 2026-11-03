import { BACK_CLASS, BackArrow } from '../../components/BackButton'
import { useNavigate } from 'react-router-dom'

import { useReceptionistAuth } from '../../lib/receptionistAuth'
import { PublicNav } from '../../components/PublicNav'
import { DeleteAccountSection } from '../../components/DeleteAccountSection'
import { Avatar, ProfileAbout } from '../../components/ProfileAbout'
import type { ReceptionistPublic } from '../../types'

export default function ReceptionistProfile() {
  const navigate = useNavigate()
  const { receptionist, signOut, updateReceptionist } = useReceptionistAuth()

  function handleSignOut() {
    navigate('/', { replace: true })
    signOut()
  }

  if (!receptionist) return null

  const rows: [string, string][] = [
    ['Full name', receptionist.full_name],
    ['Email', receptionist.email],
    ['Member since', new Date(receptionist.created_at).toLocaleDateString()],
  ]

  return (
    <div className="min-h-screen">
      <PublicNav />
      <div className="mx-auto max-w-5xl px-6 py-12">
        <button
          onClick={() => navigate(-1)}
          className={`${BACK_CLASS}`}
>
<BackArrow />
Back
</button>
        <div className="mt-3">
          <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-seal">
            Front desk
          </p>
          <h1 className="mt-1 font-display text-2xl font-medium text-ink">
            Your profile
          </h1>
        </div>

        <div className="mt-6 flex items-center gap-5 rounded-2xl border border-rule/80 bg-white/90 px-6 py-5 shadow-[0_10px_30px_-22px_rgba(22,33,28,0.4)]">
          <Avatar src={receptionist.avatar} name={receptionist.full_name} className="h-24 w-24 text-3xl" />
          <div>
            <p className="font-display text-2xl font-bold text-ink">{receptionist.full_name}</p>
            <p className="text-[15px] text-graphite">Front desk</p>
            {receptionist.bio && (
              <p className="mt-2 whitespace-pre-line text-[15px] leading-relaxed text-ink">{receptionist.bio}</p>
            )}
          </div>
        </div>

        <ProfileAbout<ReceptionistPublic>
          role="receptionist"
          endpoint="/auth/receptionist/about"
          name={receptionist.full_name}
          avatar={receptionist.avatar}
          bio={receptionist.bio}
          onSaved={updateReceptionist}
          suggestions={[
            'Front desk, morning shift (8 am to 2 pm).',
            'Front desk, evening shift (2 pm to 8 pm).',
            'I can help in English, Kannada and Hindi.',
            'Happy to help with registration and follow-up appointments.',
          ]}
        />

        <div className="mt-6 divide-y divide-rule rounded-2xl border border-rule/80 bg-white/90 shadow-[0_10px_30px_-22px_rgba(22,33,28,0.4)] overflow-hidden">
          {rows.map(([label, value]) => (
            <div key={label} className="flex flex-wrap items-center gap-3 px-5 py-4">
              <p className="w-40 shrink-0 font-mono text-[11px] uppercase tracking-[0.14em] text-graphite">
                {label}
              </p>
              <p className="text-[15px] text-ink">{value}</p>
            </div>
          ))}
        </div>

        <div className="mt-6">
          <button
            onClick={handleSignOut}
            className="border border-rule px-5 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-ink hover:bg-wash"
          >
            Sign out
          </button>
        </div>

        <DeleteAccountSection role="receptionist" />
      </div>
    </div>
  )
}
