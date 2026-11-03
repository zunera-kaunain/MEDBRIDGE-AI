/**
 * Page background — soft drifting colour glows, a dot grid, and hand-drawn
 * medical doodles (pills, stethoscope, heart-pulse…) floating over it.
 * Fixed behind everything (-z-10) on every page, decorative only.
 * (File name kept so App.tsx doesn't change.)
 */

const ICONS: Record<string, string> = {
  pill: 'M10.5 20.5a5 5 0 0 1-7-7l10-10a5 5 0 0 1 7 7zM8.5 8.5l7 7',
  cross: 'M9 3h6v6h6v6h-6v6H9v-6H3V9h6z',
  heart:
    'M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8l1 1.1L12 21l7.8-7.5 1-1.1a5.5 5.5 0 0 0 0-7.8z',
  pulse: 'M2 12h5l2-7 4 14 2-7h7',
  steth: 'M6 3v6a4 4 0 0 0 8 0V3M10 13v2a5 5 0 0 0 10 0v-1M20 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4z',
  syringe: 'M18 2l4 4M20 4l-3 3M17 7L8 16M14 4l6 6M8 16l-4 4M11 13l-3-3',
  thermo: 'M14 14.8V4a2 2 0 0 0-4 0v10.8a4 4 0 1 0 4 0z',
  drop: 'M12 2.7s6 6 6 10.3a6 6 0 0 1-12 0C6 8.7 12 2.7 12 2.7z',
  clip: 'M8 4h8v3H8zM6 5.5H5a1 1 0 0 0-1 1V21a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1V6.5a1 1 0 0 0-1-1h-1M8 12h8M8 16h5',
}

// [icon, left %, top %, size px, rotation deg, float delay s]
const DOODLES: [keyof typeof ICONS, number, number, number, number, number][] = [
  ['pill', 3, 10, 54, -20, 0],
  ['steth', 92, 8, 62, 12, 1.2],
  ['cross', 14, 30, 38, 10, 2.4],
  ['heart', 86, 26, 50, -12, 0.6],
  ['pulse', 5, 50, 70, 0, 3.1],
  ['syringe', 94, 46, 58, 25, 1.8],
  ['drop', 10, 72, 40, -8, 2.0],
  ['thermo', 90, 66, 52, 15, 0.3],
  ['clip', 4, 88, 56, -10, 2.8],
  ['pill', 93, 86, 46, 35, 1.4],
  ['cross', 48, 4, 30, -15, 3.4],
  ['heart', 28, 92, 36, 14, 0.9],
  ['pulse', 66, 94, 64, 0, 2.2],
  ['drop', 70, 6, 34, 10, 1.1],
  ['steth', 22, 8, 44, -25, 2.6],
  ['syringe', 76, 48, 40, -30, 3.0],
  ['thermo', 32, 54, 34, 8, 0.2],
  ['pill', 58, 74, 38, -40, 1.7],
]

export function DoodleBackground() {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 -z-10 overflow-hidden"
    >
      {/* base wash: warm paper fading into a hint of green */}
      <div
        className="absolute inset-0"
        style={{
          background:
            'linear-gradient(180deg, #fbfaf7 0%, #f6f6ef 45%, #eef3ee 100%)',
        }}
      />

      {/* drifting glows */}
      <div className="mb-blob mb-blob-a" />
      <div className="mb-blob mb-blob-b" />
      <div className="mb-blob mb-blob-c" />

      {/* dot grid */}
      <div className="mb-dots absolute inset-0" />

      {/* medical doodles floating over the dots */}
      {DOODLES.map(([icon, left, top, size, rot, delay], i) => (
        <svg
          key={i}
          viewBox="0 0 24 24"
          width={size}
          height={size}
          fill="none"
          stroke="#0f5c4a"
          strokeWidth="1.3"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="mb-float absolute opacity-[0.22]"
          style={{
            left: `${left}%`,
            top: `${top}%`,
            transform: `translate(-50%, -50%) rotate(${rot}deg)`,
            animationDelay: `${delay}s`,
            animationDuration: `${8 + (i % 4) * 2}s`,
          }}
        >
          <path d={ICONS[icon]} />
        </svg>
      ))}

      {/* paper grain */}
      <svg className="absolute inset-0 h-full w-full opacity-[0.035] mix-blend-multiply">
        <filter id="mb-grain">
          <feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="2" stitchTiles="stitch" />
          <feColorMatrix values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 1 0" />
        </filter>
        <rect width="100%" height="100%" filter="url(#mb-grain)" />
      </svg>
    </div>
  )
}
