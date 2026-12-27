import { useState } from 'react'
import { rupees, statusText } from '../lib/api'
import type { Dish, Order, Preview, RestaurantMatch, ToolPart } from '../lib/types'
import { VegDot } from './ui'

const LABELS: Record<string, string> = {
  add_to_group: 'Updated your dishes in the group', search_restaurants: 'Searched restaurants', get_menu: 'Opened the menu', add_to_cart: 'Updated the cart',
  view_cart: 'Checked the cart', preview_order: 'Prepared the order preview', place_order: 'Placed the order',
  track_order: 'Tracked the order', cancel_order: 'Cancelled the order',
}

// One tool call inside Genie's reply: a readable card for the result, with the raw call one click away.
export function ToolCard({ part }: { part: ToolPart }) {
  const [open, setOpen] = useState(false)
  const r = part.result
  const icon = part.status === 'run' ? <span className="size-3 animate-spin rounded-full border-2 border-stone-300 border-t-brand-500" />
    : part.status === 'ok' ? <span className="text-green-600">✓</span> : <span className="text-red-600">✕</span>

  return (
    <div className="my-2 overflow-hidden rounded-xl border border-stone-200 bg-stone-50/60">
      <button type="button" onClick={() => setOpen(!open)}
        className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-xs text-stone-500 hover:bg-stone-100">
        {icon}
        <span className="font-medium text-stone-700">{LABELS[part.name] ?? part.name}</span>
        {part.status === 'bad' && r?.error && <span className="rounded bg-red-100 px-1.5 py-0.5 font-mono text-[10px] text-red-700">{r.error}</span>}
        <span className="ml-auto font-mono text-[10px] text-stone-400">{part.name} {open ? '▴' : '▾'}</span>
      </button>
      {part.status === 'ok' && <Result name={part.name} r={r} />}
      {part.status === 'bad' && r?.message && <p className="border-t border-stone-200 px-3 py-2 text-xs text-red-700">{r.message}</p>}
      {open && (
        <pre className="max-h-64 overflow-auto border-t border-stone-200 bg-white px-3 py-2 font-mono text-[11px] leading-relaxed text-stone-600">
          {`${part.name}(${part.args || ''})\n\n${r ? JSON.stringify(r, null, 2) : '…'}`}
        </pre>
      )}
    </div>
  )
}

/* eslint-disable @typescript-eslint/no-explicit-any */
function Result({ name, r }: { name: string; r: any }) {
  if (name === 'search_restaurants') return <Restaurants list={r.restaurants} notes={r.notes} />
  if (name === 'get_menu') return <Menu dishes={r.dishes} />
  if (name === 'preview_order') return <PreviewCard p={r} />
  if (name === 'place_order' || name === 'track_order' || name === 'cancel_order') return <OrderLine o={r} />
  return null
}

function DishRow({ d }: { d: Dish }) {
  return (
    <div className={`flex items-center gap-2 py-1 text-[13px] ${d.available ? '' : 'opacity-45'}`} title={d.blocked_reason ?? ''}>
      <VegDot type={d.veg_type} />
      <span className="min-w-0 flex-1 truncate">{d.name}</span>
      {d.spice_level > 0 && <span className="text-[11px]" title={`spice ${d.spice_level}/5`}>{'🌶'.repeat(Math.min(d.spice_level, 3))}</span>}
      <span className="font-medium tabular-nums">{rupees(d.price)}</span>
    </div>
  )
}

function Restaurants({ list, notes }: { list: RestaurantMatch[]; notes: string[] }) {
  if (!list.length) return notes.length ? <p className="border-t border-stone-200 px-3 py-2 text-xs text-stone-500">{notes[0]}</p> : null
  return (
    <div className="grid gap-2 border-t border-stone-200 p-2 sm:grid-cols-2">
      {list.slice(0, 4).map((r) => (
        <div key={r.id} className="rounded-lg border border-stone-200 bg-white p-2.5">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold">{r.name}</p>
              <p className="text-[11px] text-stone-500">{r.cuisine} · {r.distance_km.toFixed(1)} km · ~{r.fastest_eta_minutes} min</p>
            </div>
            <span className="shrink-0 rounded-md bg-green-600 px-1.5 py-0.5 text-[11px] font-semibold text-white">★ {r.rating.toFixed(1)}</span>
          </div>
          <div className="mt-1.5 border-t border-dashed border-stone-200 pt-1">
            {r.top_dishes.slice(0, 3).map((d) => <DishRow key={d.id} d={d} />)}
          </div>
        </div>
      ))}
    </div>
  )
}

function Menu({ dishes }: { dishes: Dish[] }) {
  return (
    <div className="border-t border-stone-200 bg-white px-3 py-1.5">
      {dishes.slice(0, 8).map((d) => <DishRow key={d.id} d={d} />)}
      {dishes.length > 8 && <p className="py-1 text-[11px] text-stone-400">+ {dishes.length - 8} more dishes</p>}
    </div>
  )
}

function PreviewCard({ p }: { p: Preview }) {
  return (
    <div className="border-t border-stone-200 bg-white p-3">
      <p className="text-sm font-semibold">{p.restaurant_name}</p>
      <div className="mt-1.5 space-y-0.5">
        {p.items.map((i) => (
          <div key={i.dish_id} className="flex items-center gap-2 text-[13px]">
            <VegDot type={i.veg_type} /><span className="flex-1">{i.quantity} × {i.name}</span>
            <span className="tabular-nums">{rupees(i.line_total)}</span>
          </div>
        ))}
      </div>
      <div className="mt-2 flex justify-between border-t border-stone-200 pt-2 text-sm font-semibold">
        <span>Total</span><span className="tabular-nums">{rupees(p.total)}</span>
      </div>
      <p className="mt-1 text-[11px] text-stone-500">~{p.eta_minutes} min · {p.delivery_address}</p>
      {p.warnings.map((w) => <p key={w} className="mt-1 text-[11px] text-amber-700">⚠ {w}</p>)}
      <p className="mt-2 rounded-lg bg-brand-50 px-2 py-1.5 text-[12px] text-brand-700">
        Nothing is ordered until you reply <b>yes</b>{p.requires_high_value_ack ? ' — and confirm the amount once more' : ''}.
      </p>
    </div>
  )
}

function OrderLine({ o }: { o: Order }) {
  const cancelled = o.status === 'CANCELLED'
  return (
    <div className={`flex items-center gap-2 border-t border-stone-200 px-3 py-2 text-[13px] ${cancelled ? 'bg-stone-50' : 'bg-green-50'}`}>
      <span>{cancelled ? '🚫' : '📦'}</span>
      <span className="font-mono font-semibold">{o.order_id}</span>
      <span className="text-stone-500">· {statusText(o.status)} · {rupees(o.total)}</span>
    </div>
  )
}
