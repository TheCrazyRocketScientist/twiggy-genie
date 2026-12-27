import { useEffect, useState, type FormEvent } from 'react'
import { api, post, rupees, statusText } from '../lib/api'
import type { Cart, Group, Me, Meta, Order } from '../lib/types'
import { ProfileFields, profileFrom } from './ProfileFields'
import { Button, Card, Muted, VegDot } from './ui'

const STAGES = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED']

export function CartCard({ cart, hosting, onInvite }: { cart: Cart | null; hosting: boolean; onInvite: () => void }) {
  return (
    <Card title="Cart" icon="🛒">
      <div id="cart">
        {!cart || !cart.items.length ? (
          <Muted>Empty · delivering to {cart?.delivery_address.label ?? 'Home'}</Muted>
        ) : (
          <>
            <p className="text-sm font-medium">{cart.restaurant_name}</p>
            <p className="mb-2 text-xs text-stone-500">~{cart.eta_minutes} min · to {cart.delivery_address.label}: {cart.delivery_address.address_text}</p>
            {cart.items.map((i) => (
              <div key={i.dish_id} className="flex items-center gap-2 py-0.5 text-sm">
                <VegDot type={i.veg_type} /><span className="flex-1">{i.quantity} × {i.name}</span>
                <span className="tabular-nums">{rupees(i.line_total)}</span>
              </div>
            ))}
            <div className="mt-2 flex justify-between border-t border-stone-100 pt-2 text-sm font-semibold">
              <span>Total</span><span className="tabular-nums">{rupees(cart.total)}</span>
            </div>
            {cart.warnings.map((w) => <p key={w} className="mt-1 text-xs text-amber-700">⚠ {w}</p>)}
            <p className="mt-2 text-xs text-stone-400">Ask Genie to place it; it will show a preview first.</p>
          </>
        )}
      </div>
      {!hosting && (
        <div className="mt-3 border-t border-stone-100 pt-3">
          <p className="mb-2 text-xs text-stone-500">Ordering with friends? Each friend picks their own dishes, checked against their own diet and allergens.</p>
          <Button id="invite" type="button" disabled={!cart?.items.length} onClick={onInvite} className="w-full">👥 Invite friends</Button>
        </div>
      )}
    </Card>
  )
}

// Group orders (bonus). The host shares a link; friends open it, join as a guest (or sign in) and pick dishes from
// the host's restaurant. Each friend's dishes are checked server-side against the friend's own profile; only the host places.
export function GroupCard({ group, onChange, onDone }: { group: Group; onChange: () => void; onDone: () => void }) {
  const g = group
  const link = `${location.origin}/?group=${encodeURIComponent(g.code)}`
  const mine = Object.fromEntries(g.items.filter((i) => i.mine).map((i) => [i.dish_id, i.quantity]))
  const setQty = async (dish_id: string, quantity: number) => {
    try { await api(`/api/groups/${g.code}/items`, { method: 'PUT', body: JSON.stringify({ dish_id, quantity }) }) }
    catch (e) { alert((e as Error).message) }
    onChange()
  }
  return (
    <Card title="Group order" icon="👥" action={<span className="rounded-full bg-stone-100 px-2 py-0.5 text-[11px] font-medium text-stone-600">{g.status}</span>}>
      <div id="group">
        <Muted className="mb-2">{g.is_host ? "You're hosting" : `Ordering with ${g.host}`} · {g.restaurant.name}</Muted>
        {g.items.length ? g.items.map((i) => (
          <div key={`${i.member}-${i.dish_id}`} className="flex justify-between py-0.5 text-sm">
            <span><span className="text-stone-500">{i.member}:</span> {i.quantity} × {i.name}</span>
            <span className="tabular-nums">{rupees(i.line_total)}</span>
          </div>
        )) : <Muted>No friends' dishes yet.</Muted>}

        {g.split.length > 1 && (
          <div id="split" className="mt-3 rounded-xl bg-stone-50 p-2.5">
            <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-stone-500">Bill split</p>
            {g.split.map((m) => (
              <div key={`${m.host}-${m.name}`} className={`flex justify-between py-0.5 text-sm ${m.mine ? 'font-semibold' : ''}`}>
                <span>{m.name}{m.host ? ' (host)' : ''}{m.mine ? ' · you' : ''}</span>
                <span className="tabular-nums text-brand-700">{rupees(m.amount)}</span>
              </div>
            ))}
            <p className="mt-1 text-[11px] text-stone-400">Everyone pays for their own dishes. Delivery is free.</p>
          </div>
        )}

        {g.status !== 'open' ? (
          <>
            {g.order_id && <Muted className="mt-2">{g.is_host ? `Placed as ${g.order_id}.` : `${g.host} placed the order. Follow it in the Order panel.`}</Muted>}
            <Button type="button" onClick={onDone} className="mt-3 w-full">Done</Button>
          </>
        ) : g.is_host ? (
          <>
            <p className="mb-1 mt-3 text-xs text-stone-500">Share this link:</p>
            <input id="groupLink" readOnly value={link} onFocus={(e) => e.target.select()}
              className="w-full rounded-lg border border-stone-200 bg-stone-50 px-2 py-1.5 font-mono text-[11px]" />
            <p className="mt-2 text-xs text-stone-400">Ask Genie to place the order when everyone's done.</p>
            <div className="mt-2 flex gap-2">
              <Button id="copyLink" type="button" onClick={() => navigator.clipboard?.writeText(link)} className="flex-1">Copy link</Button>
              <Button id="closeGroup" type="button" variant="ghost" onClick={async () => { await api(`/api/groups/${g.code}`, { method: 'DELETE' }); onChange() }}>Close group</Button>
            </div>
          </>
        ) : (
          <>
            <p className="mb-1 mt-3 text-xs font-medium text-stone-500">Menu, checked against <i>your</i> profile:</p>
            <div className="max-h-72 overflow-y-auto pr-1">
              {g.menu.map((d) => (
                <div key={d.dish_id} className={`menuline flex items-center gap-2 py-1 text-sm ${d.blocked ? 'blocked opacity-45' : ''}`} title={d.blocked ?? ''}>
                  <VegDot type={d.veg_type} />
                  <span className="min-w-0 flex-1 truncate">{d.name} · {rupees(d.price)}</span>
                  {d.blocked ? <span className="text-xs text-stone-500">not for you</span> : (
                    <span className="flex items-center gap-1.5">
                      <QtyButton label="−" onClick={() => setQty(d.dish_id, Math.max(0, (mine[d.dish_id] || 0) - 1))} />
                      <span className="w-4 text-center tabular-nums">{mine[d.dish_id] || 0}</span>
                      <QtyButton label="+" onClick={() => setQty(d.dish_id, (mine[d.dish_id] || 0) + 1)} />
                    </span>
                  )}
                </div>
              ))}
            </div>
          </>
        )}
      </div>
    </Card>
  )
}

const QtyButton = ({ label, onClick }: { label: string; onClick: () => void }) => (
  <button type="button" onClick={onClick}
    className="grid size-6 place-items-center rounded-md border border-stone-200 text-sm hover:border-brand-500 hover:text-brand-600">{label}</button>
)

export function OrderCard({ order }: { order: Order | null }) {
  const at = order ? STAGES.indexOf(order.status) : -1
  return (
    <Card title="Order" icon="📦">
      <div id="order">
        {!order ? <Muted>No orders yet</Muted> : (
          <>
            <div className="flex justify-between text-sm"><b className="font-mono">{order.order_id}</b><span className="tabular-nums">{rupees(order.total)}</span></div>
            <p className="text-xs text-stone-500">{order.restaurant_name} · {order.items.map((i) => `${i.quantity} × ${i.name}`).join(', ')}</p>
            {order.status === 'CANCELLED' ? <p className="mt-2 text-sm font-medium text-red-600">Cancelled</p> : (
              <ol className="mt-3 space-y-0">
                {STAGES.map((s, i) => {
                  const done = i < at || order.status === 'DELIVERED'
                  const now = i === at && !done
                  return (
                    <li key={s} className="relative flex items-center gap-2.5 pb-2.5 last:pb-0">
                      {i < STAGES.length - 1 && <span className={`absolute left-[5px] top-3.5 h-full w-0.5 ${done ? 'bg-green-500' : 'bg-stone-200'}`} />}
                      <span className={`relative size-3 rounded-full ${done ? 'bg-green-500' : now ? 'bg-brand-500 ring-4 ring-brand-500/20' : 'bg-stone-200'}`} />
                      <span className={`text-sm capitalize ${done || now ? 'text-ink' : 'text-stone-400'} ${now ? 'font-semibold' : ''}`}>{statusText(s)}</span>
                    </li>
                  )
                })}
              </ol>
            )}
            <p className="mt-2 text-[11px] text-stone-400">{order.cancellable ? 'Can still be cancelled (ask Genie). ' : ''}Simulated: each stage takes under a minute.</p>
          </>
        )}
      </div>
    </Card>
  )
}

export function ProfileCard({ me, meta, onSaved }: { me: Me; meta: Meta; onSaved: (me: Me) => void }) {
  const [msg, setMsg] = useState('')
  useEffect(() => { if (msg) { const t = setTimeout(() => setMsg(''), 2500); return () => clearTimeout(t) } }, [msg])
  const save = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const p: Record<string, unknown> = profileFrom(e.currentTarget)
    delete p.city
    if (!('budget' in p)) p.budget = null
    try { onSaved(await api<Me>('/api/me/profile', { method: 'PATCH', body: JSON.stringify(p) })); setMsg('Saved') }
    catch (err) { setMsg((err as Error).message) }
  }
  return (
    <Card title="Profile" icon="🥗">
      {/* key: re-mount the uncontrolled inputs when the saved profile changes */}
      <form id="profile" key={JSON.stringify(me)} onSubmit={save}>
        <ProfileFields meta={meta} city={false} defaults={me} />
        <div className="mt-4 flex items-center gap-3">
          <Button type="submit">Save profile</Button>
          <span className="text-xs text-stone-500">{msg}</span>
        </div>
      </form>
    </Card>
  )
}

export const createGroup = () => post<Group>('/api/groups')
