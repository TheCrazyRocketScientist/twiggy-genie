import { useEffect, useRef, useState, type FormEvent } from 'react'
import { md } from '../lib/md'
import type { Msg } from '../lib/types'
import { ToolCard } from './ToolCard'
import { Button } from './ui'

const SUGGESTIONS = [
  ['🌶️', 'Something spicy under ₹300 that arrives in 30 minutes'],
  ['🥗', "What's good for a light lunch?"],
  ['📦', 'Track my order'],
  ['🛒', 'Show my cart'],
]

export function Chat({ messages, busy, onSend, voice, hint }: {
  messages: Msg[]; busy: boolean; onSend: (text: string) => void; hint: string
  voice: { available: boolean; listening: boolean; toggle: () => void }
}) {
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
        {messages.length === 0 ? <Welcome onPick={onSend} /> : (
          <div className="mx-auto flex max-w-3xl flex-col gap-4">
            {messages.map((m) => <Message key={m.id} m={m} />)}
          </div>
        )}
      </div>

      <div className="border-t border-stone-200 bg-white/80 px-4 pb-4 pt-3 backdrop-blur sm:px-8">
        <div className="mx-auto max-w-3xl">
          {messages.length > 0 && (
            <div id="suggest" className="mb-2.5 flex gap-1.5 overflow-x-auto pb-0.5">
              {SUGGESTIONS.map(([, s]) => (
                <button key={s} type="button" disabled={busy} onClick={() => onSend(s)}
                  className="shrink-0 rounded-full border border-stone-200 bg-white px-3 py-1 text-xs text-stone-600 transition hover:border-brand-500 hover:text-brand-600 disabled:opacity-50">
                  {s}
                </button>
              ))}
            </div>
          )}
          <form id="composer" onSubmit={submit}
            className="flex items-center gap-2 rounded-2xl border border-stone-200 bg-white p-1.5 pl-4 shadow-sm transition focus-within:border-brand-500 focus-within:ring-4 focus-within:ring-brand-500/10">
            <input id="input" ref={input} value={text} onChange={(e) => setText(e.target.value)} autoComplete="off" maxLength={2000}
              placeholder={hint || 'What would you like to eat?'} className="min-w-0 flex-1 bg-transparent py-1.5 text-[15px] outline-none placeholder:text-stone-400" />
            {voice.available && (
              <button id="mic" type="button" onClick={voice.toggle} title="Speak (replies are read aloud)"
                className={`grid size-9 place-items-center rounded-xl transition ${voice.listening ? 'listening animate-pulse bg-red-500 text-white' : 'text-stone-500 hover:bg-stone-100'}`}>
                <MicIcon />
              </button>
            )}
            <Button id="send" variant="primary" type="submit" disabled={busy || !text.trim()} className="rounded-xl">Send</Button>
          </form>
        </div>
      </div>
    </section>
  )
}

function Message({ m }: { m: Msg }) {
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
      </div>
    </div>
  )
}

function Welcome({ onPick }: { onPick: (s: string) => void }) {
  return (
    <div className="mx-auto flex max-w-2xl flex-col items-center pt-4 text-center sm:pt-10">
      <div className="mb-4 grid size-16 place-items-center rounded-3xl bg-brand-100 text-4xl">🧞</div>
      <h2 className="text-2xl font-bold tracking-tight">What are you in the mood for?</h2>
      <p className="mt-2 max-w-md text-stone-500">Ask in English or Hinglish. Genie only shows dishes that match your diet and allergies, and won't order until you say yes.</p>
      <div className="mt-8 grid w-full gap-2 sm:grid-cols-2">
        {SUGGESTIONS.map(([icon, s]) => (
          <button key={s} type="button" onClick={() => onPick(s)}
            className="flex items-center gap-3 rounded-2xl border border-stone-200 bg-white p-3.5 text-left text-sm shadow-sm transition hover:-translate-y-0.5 hover:border-brand-500 hover:shadow-md">
            <span className="text-xl">{icon}</span><span>{s}</span>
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

const MicIcon = () => (
  <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
    <rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
  </svg>
)
