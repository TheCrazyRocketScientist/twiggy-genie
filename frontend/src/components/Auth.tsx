import { useState, type FormEvent } from 'react'
import { post } from '../lib/api'
import type { Meta } from '../lib/types'
import { ProfileFields, profileFrom } from './ProfileFields'
import { Button, inputClass, Label } from './ui'

type Tab = 'guest' | 'demo' | 'login' | 'signup'

// invite: the group code from an invite link. Then a friend can join as a guest: just a name, diet and allergies.
export function Auth({ meta, invite, onToken }: { meta: Meta; invite: string | null; onToken: (token: string) => void }) {
  const TABS: [Tab, string][] = [...(invite ? [['guest', 'Join as guest'] as [Tab, string]] : []),
    ['demo', 'Quick demo'], ['login', 'Log in'], ['signup', 'Sign up']]
  const [tab, setTab] = useState<Tab>(invite ? 'guest' : 'demo')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = (make: (form: HTMLFormElement) => Promise<{ token: string }>) => async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    setError('')
    setBusy(true)
    try { onToken((await make(e.currentTarget)).token) }
    catch (err) { setError((err as Error).message) }
    finally { setBusy(false) }
  }
  const field = (form: HTMLFormElement, name: string) => new FormData(form).get(name) as string

  return (
    <div className="grid min-h-full place-items-center px-4 py-10">
      <div className="w-full max-w-md">
        <div className="mb-8 text-center">
          <div className="mx-auto mb-3 grid size-14 place-items-center rounded-2xl bg-brand-500 text-3xl shadow-lg shadow-brand-500/30">🧞</div>
          <h1 className="text-3xl font-bold tracking-tight">Twiggy <span className="text-brand-500">Genie</span></h1>
          <p className="mt-2 text-stone-500">Tell Genie what you feel like. It finds food that's safe for your diet and allergies, and orders only when you say yes.</p>
        </div>

        <div className="rounded-3xl border border-stone-200/80 bg-white p-6 shadow-xl shadow-stone-900/5">
          {invite && (
            <p className="mb-4 rounded-xl bg-brand-50 px-3 py-2 text-sm text-brand-700">
              👥 You've been invited to a group order. Join as a guest to pick your own dishes, no sign-up needed.
            </p>
          )}
          <div className={`mb-2 grid gap-1 rounded-xl bg-stone-100 p-1 ${invite ? 'grid-cols-4' : 'grid-cols-3'}`}>
            {TABS.map(([t, label]) => (
              <button key={t} type="button" onClick={() => { setTab(t); setError('') }}
                className={`rounded-lg py-1.5 text-sm font-medium transition ${tab === t ? 'bg-white shadow-sm' : 'text-stone-500 hover:text-ink'}`}>
                {label}
              </button>
            ))}
          </div>

          {tab === 'guest' && invite && (
            <form id="f-guest" onSubmit={submit((f) => post(`/api/groups/${encodeURIComponent(invite)}/guest`,
              { name: field(f, 'name'), ...profileFrom(f) }))}>
              <Label>Your name</Label><input name="name" required maxLength={40} placeholder="So your friends know whose dish is whose" className={inputClass} />
              <ProfileFields meta={meta} city={false} budget={false} />
              <p className="mt-3 text-xs text-stone-500">Your dishes are checked against your diet and allergies. The host places the order.</p>
              <Button variant="primary" type="submit" disabled={busy} className="mt-4 w-full py-2.5">Join the group order</Button>
            </form>
          )}
          {tab === 'demo' && (
            <form id="f-demo" onSubmit={submit((f) => post('/api/eval/token', profileFrom(f)))}>
              <p className="mt-3 text-sm text-stone-500">Creates a fresh test user with this profile (the same endpoint the automated tests use).</p>
              <ProfileFields meta={meta} />
              <Button variant="primary" type="submit" disabled={busy} className="mt-5 w-full py-2.5">Start ordering</Button>
            </form>
          )}
          {tab === 'login' && (
            <form id="f-login" onSubmit={submit((f) => post('/api/auth/login', { email: field(f, 'email'), password: field(f, 'password') }))}>
              <Label>Email</Label><input name="email" type="email" required className={inputClass} />
              <Label>Password</Label><input name="password" type="password" required className={inputClass} />
              <Button variant="primary" type="submit" disabled={busy} className="mt-5 w-full py-2.5">Log in</Button>
            </form>
          )}
          {tab === 'signup' && (
            <form id="f-signup" onSubmit={submit((f) => post('/api/auth/signup', {
              ...profileFrom(f), email: field(f, 'email'), password: field(f, 'password'), name: field(f, 'name') || null,
              address: { label: 'Home', locality: field(f, 'locality'), address_text: field(f, 'address_text') },
            }))}>
              <Label>Name</Label><input name="name" className={inputClass} />
              <Label>Email</Label><input name="email" type="email" required className={inputClass} />
              <Label>Password (8+ characters)</Label><input name="password" type="password" minLength={8} required className={inputClass} />
              <ProfileFields meta={meta} locality />
              <Label>Address</Label><input name="address_text" required placeholder="Flat, street" className={inputClass} />
              <Button variant="primary" type="submit" disabled={busy} className="mt-5 w-full py-2.5">Create account</Button>
            </form>
          )}
          {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
        </div>
      </div>
    </div>
  )
}
