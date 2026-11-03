/** Original flat illustration of a friendly doctor, drawn in the site's colours. */
export function DoctorIllustration({ className = '' }: { className?: string }) {
  const ink = '#0a1410'
  return (
    <svg
      viewBox="0 0 240 320"
      className={className}
      role="img"
      aria-label="Illustration of a smiling doctor in a white coat with a stethoscope"
    >
      {/* soft backdrop */}
      <circle cx="120" cy="170" r="110" fill="#e4eee8" />
      <circle cx="120" cy="170" r="110" fill="none" stroke="#0f5c4a" strokeOpacity="0.25" strokeWidth="2" strokeDasharray="3 7" />

      {/* floating plus badge */}
      <g transform="translate(176 52)">
        <rect width="38" height="38" rx="10" fill="#0f5c4a" stroke={ink} strokeWidth="2.5" />
        <path d="M19 9v20M9 19h20" stroke="#fff" strokeWidth="5" strokeLinecap="round" />
      </g>
      <path d="M22 96h22l6-14 10 28 7-14h14" fill="none" stroke="#0f5c4a" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />

      {/* body: white coat */}
      <path
        d="M30 320C30 246 66 214 120 214s90 32 90 106z"
        fill="#ffffff"
        stroke={ink}
        strokeWidth="3"
        strokeLinejoin="round"
      />
      {/* scrubs V-neck */}
      <path d="M97 217l23 52 23-52z" fill="#0f5c4a" stroke={ink} strokeWidth="3" strokeLinejoin="round" />
      {/* lapels */}
      <path d="M97 217l-8 70M143 217l8 70" stroke={ink} strokeWidth="3" strokeLinecap="round" fill="none" />
      {/* pocket + name badge */}
      <rect x="152" y="262" width="34" height="22" rx="4" fill="none" stroke={ink} strokeWidth="2.5" />
      <rect x="157" y="267" width="14" height="5" rx="2" fill="#0f5c4a" />
      <rect x="157" y="275" width="22" height="4" rx="2" fill="#cfcabd" />

      {/* neck */}
      <rect x="107" y="186" width="26" height="34" rx="10" fill="#e3b48f" stroke={ink} strokeWidth="3" />

      {/* stethoscope */}
      <path
        d="M95 214c-8 36 2 60 25 62 23-2 33-26 25-62"
        fill="none"
        stroke="#36413b"
        strokeWidth="5"
        strokeLinecap="round"
      />
      <circle cx="120" cy="284" r="9" fill="#d9b44a" stroke={ink} strokeWidth="3" />
      <circle cx="95" cy="212" r="4" fill="#36413b" />
      <circle cx="145" cy="212" r="4" fill="#36413b" />

      {/* ears, head */}
      <circle cx="80" cy="160" r="7" fill="#edc19b" stroke={ink} strokeWidth="3" />
      <circle cx="160" cy="160" r="7" fill="#edc19b" stroke={ink} strokeWidth="3" />
      <ellipse cx="120" cy="156" rx="40" ry="46" fill="#f2c9a5" stroke={ink} strokeWidth="3" />

      {/* hair */}
      <path
        d="M78 152C74 104 164 100 162 152c-8-20-24-30-42-30s-34 10-42 30z"
        fill="#1c1a17"
        stroke={ink}
        strokeWidth="3"
        strokeLinejoin="round"
      />

      {/* face */}
      <circle cx="105" cy="160" r="3.6" fill={ink} />
      <circle cx="135" cy="160" r="3.6" fill={ink} />
      <path d="M96 148q9-6 18-1M126 147q9-5 18 1" fill="none" stroke={ink} strokeWidth="3" strokeLinecap="round" />
      <path d="M106 178q14 14 28 0" fill="none" stroke={ink} strokeWidth="3.5" strokeLinecap="round" />
      <path d="M120 164v8" stroke="#c9946f" strokeWidth="3" strokeLinecap="round" />

      {/* head mirror / doctor's cap-light */}
      <circle cx="120" cy="116" r="7" fill="#fff" stroke={ink} strokeWidth="3" />
      <circle cx="120" cy="116" r="2.5" fill="#0f5c4a" />
    </svg>
  )
}
