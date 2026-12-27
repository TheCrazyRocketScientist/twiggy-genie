// Minimal markdown for Genie's replies: escape everything first, then **bold**, "- " bullets and line breaks.
// Because the text is escaped before any tag is added, the result is safe for dangerouslySetInnerHTML.

const esc = (s: string) =>
  s.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!)

export function md(text: string): string {
  const out: string[] = []
  let list = false
  for (const raw of esc(text).split('\n')) {
    const line = raw.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')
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
  return out.join('').replace(/(<br>)+$/, '')
}
