// Thin fetch wrapper: adds the bearer token, turns error bodies into readable messages.

const TOKEN = 'twiggy_token'
export const getToken = () => localStorage.getItem(TOKEN)
export const setToken = (t: string | null) => (t ? localStorage.setItem(TOKEN, t) : localStorage.removeItem(TOKEN))

let onUnauthorized = () => {}
export const setUnauthorizedHandler = (f: () => void) => { onUnauthorized = f }

// FastAPI errors: a string, a list of pydantic errors (422), or {error, message} from the commerce rules.
export const errText = (d: unknown): string =>
  !d ? '' : typeof d === 'string' ? d : Array.isArray(d) ? d.map((e) => e.msg).join('; ')
    : (d as { message?: string }).message || JSON.stringify(d)

export const authHeader = (): Record<string, string> => {
  const t = getToken()
  return t ? { Authorization: `Bearer ${t}` } : {}
}

export async function api<T>(path: string, opts: RequestInit = {}): Promise<T> {
  const r = await fetch(path, {
    ...opts,
    headers: { 'Content-Type': 'application/json', ...authHeader(), ...(opts.headers as Record<string, string>) },
  })
  if (r.status === 401 && getToken()) {
    onUnauthorized()
    throw new Error('Session expired')
  }
  if (!r.ok) {
    const body = await r.json().catch(() => ({}))
    throw new Error(errText(body.detail) || r.statusText || `Something went wrong (error ${r.status}). Please try again.`)
  }
  return (r.status === 204 ? null : await r.json()) as T
}

export const post = <T>(path: string, body?: unknown) =>
  api<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) })

// Server-sent events from a fetch() response (EventSource can't send the Authorization header).
export async function* sseEvents<T>(r: Response): AsyncGenerator<T> {
  const reader = r.body!.getReader()
  const dec = new TextDecoder()
  let pending = ''
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) return
      pending += dec.decode(value, { stream: true })
      const parts = pending.split('\n\n')
      pending = parts.pop()!
      for (const p of parts) if (p.startsWith('data: ')) yield JSON.parse(p.slice(6))
    }
  } finally {
    reader.cancel().catch(() => {})
  }
}

export const rupees = (n: number) => `₹${Number(n).toLocaleString('en-IN')}`
export const statusText = (s: string) => s.replaceAll('_', ' ').toLowerCase()
