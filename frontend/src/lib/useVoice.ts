// Voice (bonus). With SARVAM_API_KEY on the server: record in the browser, transcribe with Sarvam (handles
// Hinglish), and read replies with Sarvam's Indian voice. Otherwise the browser's own speech recognition and
// synthesis. Either way a spoken "yes" is sent as ordinary text, so it goes through the same confirmation gate.
import { useEffect, useRef, useState } from 'react'
import { authHeader, errText } from './api'

/* eslint-disable @typescript-eslint/no-explicit-any */
const Recognition: any = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
const canRecord = !!(navigator.mediaDevices && 'getUserMedia' in navigator.mediaDevices && 'MediaRecorder' in window)

// What the composer and the chat show while voice is in use.
export type VoicePhase = 'idle' | 'listening' | 'transcribing' | 'preparing' | 'playing'

function browserSpeak(text: string, done: () => void) {
  if (!window.speechSynthesis || !text.trim()) return done()
  speechSynthesis.cancel()
  // Same stripping as the server: markdown, [D123] dish ids, and order ids (noise when read aloud).
  const u = new SpeechSynthesisUtterance(text.replace(/[*_#`>|]/g, '').replace(/\[[A-Z]\d+\]/g, '')
    .replace(/\bORD-[0-9A-Z]+/g, 'your order').slice(0, 600))
  u.lang = 'en-IN'
  u.onend = u.onerror = done
  speechSynthesis.speak(u)
}

export function useVoice(onTranscript: (text: string) => void, setHint: (hint: string) => void) {
  const [serverVoice, setServerVoice] = useState(false)
  const [phase, setPhase] = useState<VoicePhase>('idle')
  const recorder = useRef<MediaRecorder | null>(null)
  const recognition = useRef<any>(null)
  const player = useRef<HTMLAudioElement | null>(null)

  useEffect(() => {
    fetch('/api/voice/config').then((r) => r.json()).then((c) => setServerVoice(!!c.server_voice)).catch(() => {})
  }, [])

  const available = (serverVoice && canRecord) || !!Recognition

  async function speak(text: string) {
    if (!text.trim()) return
    const done = () => setPhase('idle')
    if (!serverVoice) { setPhase('playing'); return browserSpeak(text, done) }
    setPhase('preparing')
    try {
      const r = await fetch('/api/voice/speak', {
        method: 'POST', headers: { 'Content-Type': 'application/json', ...authHeader() },
        body: JSON.stringify({ text: text.slice(0, 2500) }),
      })
      if (!r.ok) throw new Error(r.statusText)
      player.current?.pause()
      player.current = new Audio(URL.createObjectURL(await r.blob()))
      player.current.onended = player.current.onpause = done
      await player.current.play()
      setPhase('playing')
    } catch {
      setPhase('playing')
      browserSpeak(text, done)
    }
  }

  async function recordAndSend() {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    const type = MediaRecorder.isTypeSupported('audio/webm;codecs=opus') ? 'audio/webm;codecs=opus' : ''
    const rec = new MediaRecorder(stream, type ? { mimeType: type } : {})
    const chunks: Blob[] = []
    rec.ondataavailable = (e) => chunks.push(e.data)
    const stopped = new Promise((res) => (rec.onstop = res))
    recorder.current = rec
    rec.start()
    setHint('')
    setPhase('listening')
    const timer = setTimeout(() => rec.state === 'recording' && rec.stop(), 25000) // Sarvam's sync limit is 30 s
    await stopped
    clearTimeout(timer)
    stream.getTracks().forEach((t) => t.stop())
    recorder.current = null
    setPhase('transcribing')
    const form = new FormData()
    form.append('file', new Blob(chunks, { type: rec.mimeType || 'audio/webm' }), 'speech.webm')
    try {
      const r = await fetch('/api/voice/transcribe', { method: 'POST', headers: authHeader(), body: form })
      const body = await r.json()
      if (!r.ok) throw new Error(errText(body.detail))
      setPhase('idle')
      if (body.transcript) onTranscript(body.transcript)
      else setHint("Didn't catch that. Try again or type.")
    } catch (e) {
      setPhase('idle')
      setHint(`Voice failed (${(e as Error).message}). Type instead.`)
    }
  }

  function toggle() {
    player.current?.pause()
    window.speechSynthesis?.cancel()
    if (serverVoice && canRecord) {
      if (recorder.current?.state === 'recording') return recorder.current.stop()
      recordAndSend().catch((e) => { setPhase('idle'); setHint(`Microphone unavailable (${e.message}).`) })
      return
    }
    if (recognition.current) return recognition.current.stop()
    const rec = new Recognition()
    rec.lang = 'en-IN'
    rec.interimResults = true
    rec.onresult = (e: any) => {
      const r = e.results[e.results.length - 1]
      if (r.isFinal) onTranscript(r[0].transcript)
      else setHint(r[0].transcript)
    }
    rec.onerror = (e: any) => setHint(`Voice input failed (${e.error}). Type instead.`)
    rec.onend = () => { setPhase('idle'); recognition.current = null }
    recognition.current = rec
    setHint('')
    setPhase('listening')
    rec.start()
  }

  return { available, phase, listening: phase === 'listening', toggle, speak }
}
