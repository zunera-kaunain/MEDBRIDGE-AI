// components/RecordingPanel.tsx
import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button } from './ui'
import { api, getToken } from '../lib/api'

// Browsers can't set an Authorization header on a WebSocket handshake, so
// the same JWT used everywhere else travels as a query param here instead.
//
// In development the backend is on port 8000 next to the Vite dev server. In
// a deployed build FastAPI serves the page itself, so the socket goes to the
// same host over wss:// (needed behind an HTTPS tunnel).
const WS_URL = (sessionId: string, token: string) => {
  const host = import.meta.env.DEV
    ? `${window.location.hostname}:8000`
    : window.location.host
  const scheme = !import.meta.env.DEV && window.location.protocol === 'https:' ? 'wss' : 'ws'
  return `${scheme}://${host}/ws/session/${sessionId}?token=${encodeURIComponent(token)}`
}

type TranscriptEvent =
  | { type: 'partial'; text: string }
  | { type: 'final'; segment: { text: string } }
  | { type: 'status'; status: string }
  | { type: 'error'; message: string }

export function RecordingPanel({ sessionId }: { sessionId: string }) {
  const navigate = useNavigate()
  const [recording, setRecording] = useState(false)
  const [partialText, setPartialText] = useState('')
  const [finalLines, setFinalLines] = useState<string[]>([])
  const [elapsed, setElapsed] = useState(0)
  const [error, setError] = useState('')
  const [finishing, setFinishing] = useState(false)

  const wsRef = useRef<WebSocket | null>(null)
  const audioCtxRef = useRef<AudioContext | null>(null)
  const processorRef = useRef<ScriptProcessorNode | null>(null)
  const flushPcmRef = useRef<(() => void) | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const timerRef = useRef<number | null>(null)

  async function startRecording() {
    setPartialText('')
    setFinalLines([])
    setElapsed(0)
    setError('')

    const token = getToken()
    if (!token) {
      setError('You are signed out. Please sign in again.')
      return
    }

    const ws = new WebSocket(WS_URL(sessionId, token))
    ws.binaryType = 'arraybuffer'
    wsRef.current = ws

    ws.onmessage = (event) => {
      const data: TranscriptEvent = JSON.parse(event.data)
      if (data.type === 'partial') {
        setPartialText(data.text)
      } else if (data.type === 'final') {
        setFinalLines((prev) => [...prev, data.segment.text])
        setPartialText('')
      } else if (data.type === 'error') {
        setError('Transcription problem. Check the connection and try again.')
      }
    }

    ws.onclose = (event) => {
      if (event.code === 1008) {
        setError(
          'Recording was refused. Confirm patient consent first, or sign in again. A confirmed case sheet cannot be re-recorded.',
        )
      } else if (event.code !== 1000 && event.code !== 1005) {
        setError('Connection to the server was lost. Press Stop, then Start to continue.')
      }
    }

    let stream: MediaStream
    try {
      // Ask the browser to clean the signal before it reaches us: remove
      // background noise and echo, and even out the volume.
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      })
    } catch {
      ws.close()
      setError('Microphone not available. Allow microphone access in the browser and try again.')
      return
    }
    streamRef.current = stream

    const audioCtx = new AudioContext({ sampleRate: 16000 })
    audioCtxRef.current = audioCtx

    const source = audioCtx.createMediaStreamSource(stream)
    const processor = audioCtx.createScriptProcessor(4096, 1, 1)
    processorRef.current = processor

    let pcmBuffer: number[] = []
    const samplesPerSecond = audioCtx.sampleRate

    processor.onaudioprocess = (e) => {
      const input = e.inputBuffer.getChannelData(0)
      for (let i = 0; i < input.length; i++) pcmBuffer.push(input[i])

      if (pcmBuffer.length >= samplesPerSecond) {
        const chunk = pcmBuffer.slice(0, samplesPerSecond)
        pcmBuffer = pcmBuffer.slice(samplesPerSecond)

        const int16 = new Int16Array(chunk.length)
        for (let i = 0; i < chunk.length; i++) {
          const s = Math.max(-1, Math.min(1, chunk[i]))
          int16[i] = s < 0 ? s * 0x8000 : s * 0x7fff
        }

        if (ws.readyState === WebSocket.OPEN) {
          ws.send(int16.buffer)
        }
      }
    }

    // On stop, send whatever is left (under one second) instead of dropping it.
    // It is padded with silence to a full second, which is what the server expects.
    flushPcmRef.current = () => {
      if (pcmBuffer.length === 0 || ws.readyState !== WebSocket.OPEN) return
      const int16 = new Int16Array(samplesPerSecond)
      for (let i = 0; i < pcmBuffer.length && i < samplesPerSecond; i++) {
        const s = Math.max(-1, Math.min(1, pcmBuffer[i]))
        int16[i] = s < 0 ? s * 0x8000 : s * 0x7fff
      }
      pcmBuffer = []
      ws.send(int16.buffer)
    }

    source.connect(processor)
    processor.connect(audioCtx.destination)

    timerRef.current = window.setInterval(() => {
      setElapsed((prev) => prev + 1)
    }, 1000)

    setRecording(true)
  }

  function stopRecording() {
    const ws = wsRef.current

    flushPcmRef.current?.()
    flushPcmRef.current = null
    processorRef.current?.disconnect()
    audioCtxRef.current?.close()
    streamRef.current?.getTracks().forEach((track) => track.stop())

    if (timerRef.current) window.clearInterval(timerRef.current)

    setRecording(false)

    const openReport = () => navigate(`/app/sessions/${sessionId}/report`)
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      openReport()
      return
    }

    // The server still has to transcribe the last few seconds of audio and
    // save the transcript. Closing the connection now, or opening the report
    // straight away, could build the case sheet from a cut-off transcript.
    // So wait until the server closes the connection (it does so when it is
    // finished), with a time limit so the screen can never hang.
    setFinishing(true)
    const giveUp = window.setTimeout(openReport, 30000)
    ws.addEventListener('close', () => {
      window.clearTimeout(giveUp)
      openReport()
    })
    ws.send('stop')
  }

  async function discardConsultation() {
    if (!window.confirm('Discard this consultation? This cannot be undone.')) return

    wsRef.current?.send('stop')
    wsRef.current?.close()
    processorRef.current?.disconnect()
    audioCtxRef.current?.close()
    streamRef.current?.getTracks().forEach((track) => track.stop())
    if (timerRef.current) window.clearInterval(timerRef.current)
    setRecording(false)

    try {
      await api(`/api/sessions/${sessionId}`, { method: 'DELETE' })
    } catch {
      // Session may already be gone — proceed regardless.
    }
    navigate('/app/patients')
  }

  const mm = String(Math.floor(elapsed / 60)).padStart(2, '0')
  const ss = String(elapsed % 60).padStart(2, '0')

  return (
    <div className="rounded-2xl border border-rule/80 bg-white/90 shadow-[0_10px_30px_-22px_rgba(22,33,28,0.4)] overflow-hidden">
      <div className="flex items-center justify-between border-b border-rule bg-wash px-7 py-3">
        <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-graphite">
          Live Transcript
        </p>
        {recording && (
          <span className="flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-[0.18em] text-flag">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-flag" />
            Rec {mm}:{ss}
          </span>
        )}
      </div>

      <div className="px-7 py-7">
        <div className="flex gap-3">
          <div className="flex-1" data-shortcut="record">
            <Button
              onClick={recording ? stopRecording : startRecording}
              variant={recording ? 'quiet' : 'primary'}
              disabled={finishing}
            >
              {finishing ? 'Finishing transcript...' : recording ? 'Stop Recording' : 'Start Recording'}
            </Button>
          </div>
          <button
            onClick={discardConsultation}
            className="shrink-0 border border-flag px-4 py-3 font-mono text-[11px] uppercase tracking-[0.12em] text-flag transition-colors hover:bg-flag hover:text-paper"
          >
            Discard
          </button>
        </div>

        {error && (
          <p role="alert" className="mt-4 border border-flag px-3 py-2 text-sm text-flag">
            {error}
          </p>
        )}

        <div className="mt-7 min-h-[120px] space-y-3 border-t border-rule pt-6">
          {finalLines.length === 0 && !partialText && (
            <p className="text-sm text-graphite italic">
              Transcript will appear here once recording begins.
            </p>
          )}

          {finalLines.map((line, i) => (
            <p key={i} className="text-[15px] leading-relaxed text-ink">
              {line}
            </p>
          ))}

          {partialText && (
            <p className="text-[15px] leading-relaxed text-graphite italic">
              {partialText}
            </p>
          )}
        </div>
      </div>
    </div>
  )
}