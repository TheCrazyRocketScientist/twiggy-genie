// Minimal markdown for Genie's replies: escape everything first, then **bold**, "- " bullets and line breaks.
// Because the text is escaped before any tag is added, the result is safe for dangerouslySetInnerHTML.

const esc = (s: string) =>
  s.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!)

// The prompt asks for no dashes; this makes sure of it, even in older stored replies.
const undash = (s: string) =>
  s.replace(/(\d)\s*[–—]\s*(\d)/g, '$1 to $2')   // ₹200–300 -> ₹200 to 300
    .replace(/\s*[—–]\s*/g, ', ')
    .replace(/~\s*(\d)/g, 'about $1')

// Colour the parts people scan for: prices and delivery times.
const tint = (s: string) =>
  s.replace(/₹\s?\d[\d,]*/g, '<span class="price">$&</span>')
    .replace(/\b\d+\s?(?:min|mins|minutes)\b/g, '<span class="eta">$&</span>')

export function md(text: string): string {
  const out: string[] = []
  let list = false
  for (const raw of esc(undash(text)).split('\n')) {
    const line = tint(raw.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>'))
    const item = line.match(/^\s*[-*]\s+(.*)/)
    if (item) {
      if (!list) { out.push('<ul>'); list = true }
      out.push(`<li>${item[1]}</li>`)
      continue
    }
    if (list) { out.push('</ul>'); list = false }
    out.push(line + '<br>')
  }
  if (list) out.push('</ul>')
  return out.join('').replace(/(<br>)+<ul>/g, '<ul>').replace(/<\/ul>(<br>)+/g, '</ul>').replace(/(<br>)+$/, '')
}
