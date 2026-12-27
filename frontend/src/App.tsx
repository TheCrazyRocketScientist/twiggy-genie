import { useCallback, useEffect, useRef, useState } from 'react'
import { Auth } from './components/Auth'
import { Chat } from './components/Chat'
import { CartCard, createGroup, GroupCard, OrderCard, ProfileCard } from './components/SidePanel'
import { Button } from './components/ui'
import { api, authHeader, errText, getToken, rupees, setToken, setUnauthorizedHandler, sseEvents, statusText } from './lib/api'
import type { Cart, Group, Me, Meta, Msg, Order, Part, ToolPart } from './lib/types'
import { icon, useIndiaTime, type Context } from './lib/context'
import { useVoice } from './lib/useVoice'

const CART_TOOLS = new Set(['add_to_cart', 'preview_order', 'place_order', 'view_cart'])
const CONV = 'twiggy_conv'
const GROUP = 'twiggy_group'
let nextId = 0
const uid = () => `m${++nextId}`

// Chat events from POST /api/chat (see app/agent.py run_turn).
type ChatEvent =
  | { type: 'conversation'; id: string }
  | { type: 'text'; delta: string }
  | { type: 'tool_call'; id: string; name: string; args: string }
  | { type: 'tool_result'; id: string; name: string; ok: boolean; result: any } // eslint-disable-line @typescript-eslint/no-explicit-any
  | { type: 'done'; tool_calls: number; latency_s: number; usage: { cost: number } }
  | { type: 'error'; message: string }

// A group invite link (?group=CODE) is remembered across sign-in.
const joinCode = new URLSearchParams(location.search).get('group')
if (joinCode) localStorage.setItem(GROUP, joinCode)

export default function App() {
  const [meta, setMeta] = useState<Meta | null>(null)
  const [token, setTok] = useState(getToken())
  const [me, setMe] = useState<Me | null>(null)
  const [messages, setMessages] = useState<Msg[]>([])
  const [busy, setBusy] = useState(false)
  const [cart, setCart] = useState<Cart | null>(null)
  const [group, setGroup] = useState<Group | null>(null)
  const [order, setOrder] = useState<Order | null>(null)
  const [hint, setHint] = useState('')
  const [ctx, setCtx] = useState<Context | null>(null)
  const conv = useRef(localStorage.getItem(CONV))
  const watching = useRef<string | null>(null)

  const newChat = () => { conv.current = null; localStorage.removeItem(CONV); setMessages([]) }
  const logout = useCallback(() => {
    const t = getToken()
    if (t) fetch('/api/auth/logout', { method: 'POST', headers: { Authorization: `Bearer ${t}` } })
    setToken(null); setTok(null); setMe(null); watching.current = null
    setCart(null); setGroup(null); setOrder(null); newChat()
    localStorage.removeItem(GROUP) // the next account must not inherit this one's group; only an invite link sets it
  }, [])
  useEffect(() => setUnauthorizedHandler(logout), [logout])
  useEffect(() => { api<Meta>('/api/meta').then(setMeta) }, [])

  const refreshCart = useCallback(() => { api<Cart>('/api/cart').then(setCart).catch(() => {}) }, [])
  const addMessage = (m: Msg) => setMessages((ms) => [...ms, m])

  // Live tracking: one SSE stream per order; status changes after the first event are also posted into the chat.
  const watchOrder = useCallback(async (orderId: string) => {
    if (watching.current === orderId) return
    watching.current = orderId
    try {
      const r = await fetch(`/api/orders/${encodeURIComponent(orderId)}/events`, { headers: authHeader() })
      if (!r.ok) return
      let first = true
      for await (const { order: o } of sseEvents<{ order: Order }>(r)) {
        if (watching.current !== orderId) break
        setOrder(o)
        if (!first) addMessage({ id: uid(), role: 'assistant', parts: [{ kind: 'text', text: `📦 Order **${o.order_id}** is now **${statusText(o.status)}**.` }] })
        first = false
      }
    } finally {
      if (watching.current === orderId) watching.current = null
    }
  }, [])

  const refreshGroup = useCallback(async () => {
    const code = localStorage.getItem(GROUP)
    if (!code) return setGroup(null)
    try { setGroup(await api<Group>(`/api/groups/${encodeURIComponent(code)}`)) }
    catch { localStorage.removeItem(GROUP); setGroup(null) }
  }, [])

  // After sign-in: profile, side panel, and the stored conversation.
  useEffect(() => {
    if (!token) return
    api<Me>('/api/me').then(setMe).catch(() => {})
    refreshCart(); refreshGroup()
    api<Context>('/api/context').then(setCtx).catch(() => setCtx(null)) // page works the same without it
    api<Order>('/api/orders/track').then((o) => { setOrder(o); watchOrder(o.order_id) }).catch(() => {})
    if (conv.current) restore(conv.current).then(setMessages).catch(newChat)
  }, [token, refreshCart, refreshGroup, watchOrder])

  // Group panel polls while a group is open (paused in hidden tabs); the host's cart includes friends' dishes.
  useEffect(() => {
    // Keep polling after the host places it, so friends see the order move until it's delivered or cancelled.
    const following = group?.order && !['DELIVERED', 'CANCELLED'].includes(group.order.status)
    if (!group || (group.status !== 'open' && !following)) return
    const t = setInterval(() => { if (document.hidden) return; refreshGroup(); if (group.is_host) refreshCart() }, 5000)
    return () => clearInterval(t)
  }, [group, refreshGroup, refreshCart])

  const voice = useVoice((t) => send(t, { spoken: true }), setHint) // send is a hoisted function declaration

  async function send(text: string, { spoken = false } = {}) {
    if (!text.trim() || busy) return
    setBusy(true)
    const reply: Msg = { id: uid(), role: 'assistant', parts: [] }
    setMessages((ms) => [...ms, { id: uid(), role: 'user', parts: [{ kind: 'text', text }] }, reply])
    const update = () => setMessages((ms) => [...ms.slice(0, -1), { ...reply, parts: reply.parts.map((p) => ({ ...p })) }])
    const appendText = (t: string) => {
      const last = reply.parts.at(-1)
      if (last?.kind === 'text') last.text += t
      else reply.parts.push({ kind: 'text', text: t })
    }
    let said = ''
    try {
      const r = await fetch('/api/chat', {
        method: 'POST', headers: { 'Content-Type': 'application/json', ...authHeader() },
        body: JSON.stringify({
          message: text, ...(conv.current ? { conversation_id: conv.current } : {}),
          // A friend in an open group: Genie can add their dishes to it (the host's own chat is ordinary).
          ...(group && !group.is_host && group.status === 'open' ? { group_code: group.code } : {}),
        }),
      })
      if (!r.ok) throw new Error(errText((await r.json().catch(() => ({}))).detail) || r.statusText)
      for await (const e of sseEvents<ChatEvent>(r)) {
        if (e.type === 'conversation') { conv.current = e.id; localStorage.setItem(CONV, e.id) }
        else if (e.type === 'text') { appendText(e.delta); said += e.delta }
        else if (e.type === 'tool_call') reply.parts.push({ kind: 'tool', id: e.id, name: e.name, args: e.args, status: 'run' })
        else if (e.type === 'tool_result') {
          const p = reply.parts.find((x): x is ToolPart => x.kind === 'tool' && x.id === e.id)
          if (p) { p.status = e.ok ? 'ok' : 'bad'; p.result = e.result }
          if (CART_TOOLS.has(e.name)) refreshCart()
          if (e.name === 'add_to_group') refreshGroup()
          if (e.ok && e.result.order_id) { setOrder(e.result); watchOrder(e.result.order_id) }
        }
        else if (e.type === 'done') reply.meta = `${e.tool_calls} tool call(s) · ${e.latency_s}s · $${e.usage.cost.toFixed(5)}`
        else if (e.type === 'error') appendText(`\n\n⚠️ ${e.message}`)
        update()
      }
    } catch (err) {
      appendText(`⚠️ ${(err as Error).message}`)
      update()
    }
    setBusy(false)
    if (spoken) voice.speak(said)
  }

  if (!meta) return <div className="grid h-full place-items-center text-stone-400">Loading…</div>
  if (!token || !me) {
    return token ? <div className="grid h-full place-items-center text-stone-400">Signing in…</div>
      : <Auth meta={meta} invite={localStorage.getItem(GROUP)} onToken={(t) => { setToken(t); newChat(); setTok(t) }} />
  }

  return (
    <div className="flex h-full flex-col">
      <header className="flex h-14 shrink-0 items-center gap-3 border-b border-stone-200 bg-white px-4 sm:px-6">
        <div className="flex items-center gap-2">
          <span className="grid size-8 place-items-center rounded-xl bg-brand-500 text-lg shadow-sm shadow-brand-500/30">🧞</span>
          <h1 className="whitespace-nowrap text-lg font-bold tracking-tight">Twiggy <span className="text-brand-500">Genie</span></h1>
        </div>
        <ProfileChips me={me} ctx={ctx} />
        <div className="flex-1" />
        <Button id="newChat" variant="ghost" onClick={newChat}>New chat</Button>
        <Button id="logout" variant="secondary" onClick={logout}>Log out</Button>
      </header>

      <main id="app" className="min-h-0 flex-1 overflow-y-auto lg:grid lg:grid-cols-[minmax(0,1fr)_380px] lg:overflow-hidden">
        <Chat messages={messages} busy={busy} onSend={(t) => send(t)} voice={voice} hint={hint} ctx={ctx} />
        <aside className="space-y-3 border-t border-stone-200 bg-stone-50 p-4 lg:overflow-y-auto lg:border-l lg:border-t-0">
          <CartCard cart={cart} hosting={!!group?.is_host}
            onInvite={async () => {
              try { const g = await createGroup(); localStorage.setItem(GROUP, g.code); setGroup(g) }
              catch (e) { alert((e as Error).message) }
            }} />
          {group && <GroupCard group={group} onChange={() => { refreshGroup(); refreshCart() }}
            onDone={() => { localStorage.removeItem(GROUP); setGroup(null); history.replaceState(null, '', '/') }} />}
          {/* A friend in a group follows the host's order here (read-only: only the host can cancel). */}
          <OrderCard order={order ?? (group && !group.is_host ? group.order : null)} />
          <ProfileCard me={me} meta={meta} onSaved={(m) => { setMe(m); refreshCart() }} />
        </aside>
      </main>
    </div>
  )
}

function ProfileChips({ me, ctx }: { me: Me; ctx: Context | null }) {
  const { time } = useIndiaTime()
  const chip = 'hidden md:inline-flex items-center rounded-full px-2.5 py-1 text-xs font-medium'
  return (
    <div id="profileChip" className="ml-2 flex items-center gap-1.5">
      <span className={`${chip} bg-stone-100 text-stone-700`}>{me.name || me.email || 'Demo user'}</span>
      <span className={`${chip} ${me.diet === 'nonveg' ? 'bg-red-50 text-red-700' : 'bg-green-50 text-green-700'}`}>{me.diet}</span>
      <span className={`${chip} ${me.allergens.length ? 'bg-amber-50 text-amber-800' : 'bg-stone-100 text-stone-600'}`}>
        {me.allergens.length ? `no ${me.allergens.join(', ').replaceAll('_', ' ')}` : 'no allergies'}
      </span>
      <span id="weatherChip" className={`${chip} bg-stone-100 text-stone-600`}>{ctx ? `${icon(ctx)} ${ctx.weather ? `${ctx.weather.temp_c}°C · ` : ''}` : '📍 '}{me.city} · <span className="ml-1 tabular-nums">{time}</span></span>
      {me.budget ? <span className={`${chip} bg-stone-100 text-stone-600`}>budget {rupees(me.budget)}</span> : null}
    </div>
  )
}

// Re-render a stored conversation (OpenAI-format messages) after a reload.
async function restore(id: string): Promise<Msg[]> {
  const { messages } = await api<{ messages: any[] }>(`/api/conversations/${id}`) // eslint-disable-line @typescript-eslint/no-explicit-any
  const out: Msg[] = []
  const tools: Record<string, ToolPart> = {}
  let reply: Msg | null = null
  for (const m of messages) {
    if (m.role === 'user') { out.push({ id: uid(), role: 'user', parts: [{ kind: 'text', text: m.content }] }); reply = null; continue }
    if (m.role === 'assistant') {
      if (!reply) { reply = { id: uid(), role: 'assistant', parts: [] }; out.push(reply) }
      for (const tc of m.tool_calls || []) {
        const p: ToolPart = { kind: 'tool', id: tc.id, name: tc.function.name, args: tc.function.arguments, status: 'run' }
        tools[tc.id] = p
        reply.parts.push(p as Part)
      }
      if (m.content) reply.parts.push({ kind: 'text', text: m.content })
    }
    if (m.role === 'tool' && tools[m.tool_call_id]) {
      const p = tools[m.tool_call_id]
      p.status = m.is_error ? 'bad' : 'ok'
      try { p.result = JSON.parse(m.content) } catch { p.result = { message: m.content } }
    }
  }
  return out
}
