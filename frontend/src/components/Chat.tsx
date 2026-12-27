import { useEffect, useRef, useState, type FormEvent } from 'react'
import { md } from '../lib/md'
import type { Msg } from '../lib/types'
import type { VoicePhase } from '../lib/useVoice'
import { greeting, icon, suggestions, theme, useIndiaTime, weatherText, type Context } from '../lib/context'
import { ToolCard } from './ToolCard'
import { Button } from './ui'

export function Chat({ messages, busy, onSend, voice, hint, ctx }: {
  messages: Msg[]; busy: boolean; onSend: (text: string) => void; hint: string; ctx: Context | null
  voice: { available: boolean; listening: boolean; phase: VoicePhase; toggle: () => void }
}) {
  const capturing = voice.phase === 'listening' || voice.phase === 'transcribing'
  const placeholder = voice.phase === 'listening' ? "Listening… press the mic button when you're done talking"
    : voice.phase === 'transcribing' ? 'Transcribing your input…' : hint || 'What would you like to eat?'
  const lastAssistant = messages.findLastIndex((m) => m.role === 'assistant')
  const picks = suggestions(ctx)
  const [text, setText] = useState('')
  const log = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)

  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight }) }, [messages])
  useEffect(() => { if (!busy) input.current?.focus() }, [busy])

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!text.trim() || busy) return
    onSend(text)
    setText('')
  }

  return (
    <section className="flex h-[calc(100dvh-3.5rem)] min-h-0 min-w-0 flex-col lg:h-auto">
      <div id="log" ref={log} className="flex-1 overflow-y-auto px-4 py-6 sm:px-8">
        {messages.length === 0 && voice.phase !== 'transcribing' ? <Welcome onPick={onSend} ctx={ctx} picks={picks} /> : (
          <div className="mx-auto flex max-w-3xl flex-col gap-4">
            {messages.map((m, i) => <Message key={m.id} m={m} audio={i === lastAssistant ? voice.phase : 'idle'} />)}
            {voice.phase === 'transcribing' && <Message m={{ id: 'pending', role: 'assistant', parts: [] }} audio="idle" />}
          </div>
        )}
      </div>

      <div className="border-t border-stone-200 bg-white/80 px-4 pb-4 pt-3 backdrop-blur sm:px-8">
        <div className="mx-auto max-w-3xl">
          {messages.length > 0 && (
            <div id="suggest" className="mb-2.5 flex gap-1.5 overflow-x-auto pb-0.5">
              {picks.map(([, s]) => (
                <button key={s} type="button" disabled={busy} onClick={() => onSend(s)}
                  className="shrink-0 rounded-full border border-stone-200 bg-white px-3 py-1 text-xs text-stone-600 transition hover:border-brand-500 hover:text-brand-600 disabled:opacity-50">
                  {s}
                </button>
              ))}
            </div>
          )}
          <form id="composer" onSubmit={submit}
            className="flex items-center gap-2 rounded-2xl border border-stone-200 bg-white p-1.5 pl-4 shadow-sm transition focus-within:border-brand-500 focus-within:ring-4 focus-within:ring-brand-500/10">
            <input id="input" ref={input} value={capturing ? '' : text} onChange={(e) => setText(e.target.value)} autoComplete="off" maxLength={2000}
              disabled={capturing} placeholder={placeholder}
              className={`min-w-0 flex-1 bg-transparent py-1.5 text-[15px] outline-none placeholder:text-stone-400 ${capturing ? 'cursor-not-allowed italic' : ''}`} />
            {voice.available && (
              <button id="mic" type="button" onClick={voice.toggle} title="Speak (replies are read aloud)"
                className={`grid size-9 place-items-center rounded-xl transition ${voice.listening ? 'listening animate-pulse bg-red-500 text-white' : 'text-stone-500 hover:bg-stone-100'}`}>
                <MicIcon />
              </button>
            )}
            <Button id="send" variant="primary" type="submit" disabled={busy || capturing || !text.trim()} className="rounded-xl">Send</Button>
          </form>
        </div>
      </div>
    </section>
  )
}

function Message({ m, audio }: { m: Msg; audio: VoicePhase }) {
  if (m.role === 'user') {
    const t = m.parts[0]
    return (
      <div className="msg user flex justify-end">
        <div className="max-w-[80%] rounded-2xl rounded-br-md bg-ink px-4 py-2.5 text-[15px] text-white">{t?.kind === 'text' ? t.text : ''}</div>
      </div>
    )
  }
  return (
    <div className="msg assistant flex gap-3">
      <div className="grid size-8 shrink-0 place-items-center rounded-full bg-brand-100 text-base">🧞</div>
      <div className="min-w-0 max-w-[90%] flex-1">
        <div className="rounded-2xl rounded-tl-md border border-stone-200/80 bg-white px-4 py-3 shadow-sm">
          {m.parts.length === 0 && <Typing />}
          {m.parts.map((p, i) => p.kind === 'tool' ? <ToolCard key={p.id || i} part={p} />
            : <div key={i} className="prose-chat text-[15px] leading-relaxed" dangerouslySetInnerHTML={{ __html: md(p.text) }} />)}
        </div>
        {m.meta && <div className="meta mt-1 pl-1 text-[11px] text-stone-400">{m.meta}</div>}
        {(audio === 'preparing' || audio === 'playing') && (
          <div id="audioState" className="mt-1 flex items-center gap-1.5 pl-1 text-xs text-brand-700">
            {audio === 'preparing' ? <><Spinner /> Preparing audio…</> : <><SoundBars /> Speaking… tap the mic to stop</>}
          </div>
        )}
      </div>
    </div>
  )
}

function Welcome({ onPick, ctx, picks }: { onPick: (s: string) => void; ctx: Context | null; picks: [string, string][] }) {
  const { time, date } = useIndiaTime()
  return (
    <div className="mx-auto flex max-w-2xl flex-col items-center pt-4 text-center sm:pt-10">
      {ctx ? (
        <div id="contextBanner" className={`mb-6 flex w-full items-center gap-4 rounded-3xl bg-gradient-to-br p-5 text-left shadow-lg ${theme(ctx)}`}>
          <span className="text-5xl drop-shadow">{icon(ctx)}</span>
          <div className="flex-1">
            <p className="text-xl font-bold">{greeting(ctx)}</p>
            <p className="text-sm opacity-90">{weatherText(ctx)}. Genie's suggestions below fit the time and the weather.</p>
          </div>
          <div id="clock" className="shrink-0 text-right">
            <p className="text-2xl font-bold tabular-nums leading-tight">{time}</p>
            <p className="text-xs opacity-80">{date} · IST</p>
          </div>
        </div>
      ) : <div className="mb-4 grid size-16 place-items-center rounded-3xl bg-brand-100 text-4xl">🧞</div>}
      <h2 className="text-2xl font-bold tracking-tight">What are you in the mood for?</h2>
      <p className="mt-2 max-w-md text-stone-500">Ask in English or Hinglish. Genie only shows dishes that match your diet and allergies, and won't order until you say yes.</p>
      <div className="mt-8 grid w-full gap-2 sm:grid-cols-2">
        {picks.map(([emoji, s]) => (
          <button key={s} type="button" onClick={() => onPick(s)}
            className="flex items-center gap-3 rounded-2xl border border-stone-200 bg-white p-3.5 text-left text-sm shadow-sm transition hover:-translate-y-0.5 hover:border-brand-500 hover:shadow-md">
            <span className="text-xl">{emoji}</span><span>{s}</span>
          </button>
        ))}
      </div>
    </div>
  )
}

const Typing = () => (
  <div className="flex gap-1 py-1.5">
    {[0, 150, 300].map((d) => <span key={d} className="size-2 animate-bounce rounded-full bg-stone-300" style={{ animationDelay: `${d}ms` }} />)}
  </div>
)

const Spinner = () => <span className="size-3 animate-spin rounded-full border-2 border-brand-200 border-t-brand-600" />

const SoundBars = () => (
  <span className="flex h-3 items-end gap-0.5">
    {[0, 200, 400].map((d) => <span key={d} className="h-full w-0.5 origin-bottom animate-pulse rounded bg-brand-600" style={{ animationDelay: `${d}ms` }} />)}
  </span>
)

const MicIcon = () => (
  <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
    <rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
  </svg>
)
