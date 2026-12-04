// 報表說明（Report.description）的格式：
// - 段落之間空一行（\n\n）；第一段是「重點」，其餘是細節。
// - 段落裡以「・」開頭的行是清單項目，連續的「・」行合成一個清單。
// 舊報表（已凍結）的說明沒有換行：依「。」切句，前 1–2 句（約 80 字內）當重點，其餘每兩句一段。

export type DescBlock = { type: 'p'; text: string } | { type: 'ul'; items: string[] }
export type Description = { lead: DescBlock[]; rest: DescBlock[]; restChars: number }

const BULLET = '・'

function blocksOf(paragraph: string): DescBlock[] {
  const out: DescBlock[] = []
  let text: string[] = []
  let items: string[] = []
  const flushText = () => {
    if (text.length) out.push({ type: 'p', text: text.join('') })
    text = []
  }
  const flushItems = () => {
    if (items.length) out.push({ type: 'ul', items })
    items = []
  }
  for (const raw of paragraph.split('\n')) {
    const line = raw.trim()
    if (!line) continue
    if (line.startsWith(BULLET)) {
      flushText()
      const item = line.slice(BULLET.length).trim()
      if (item) items.push(item)
    } else {
      flushItems()
      text.push(line)
    }
  }
  flushText()
  flushItems()
  return out
}

const OPEN = '「『（('
const CLOSE = '」』）)'
/** 依「。」切句，句號留在句尾；引號、括號裡的「。」不切。 */
export function sentences(s: string): string[] {
  const out: string[] = []
  let depth = 0
  let cur = ''
  for (const ch of s) {
    cur += ch
    if (OPEN.includes(ch)) depth++
    else if (CLOSE.includes(ch)) depth = Math.max(0, depth - 1)
    else if (ch === '。' && depth === 0) {
      out.push(cur.trim())
      cur = ''
    }
  }
  if (cur.trim()) out.push(cur.trim())
  return out.filter(Boolean)
}

const chars = (blocks: DescBlock[]) => blocks.reduce((n, b) => n + (b.type === 'p' ? b.text.length : b.items.join('').length), 0)

export function parseDescription(raw: string | null | undefined): Description {
  const s = (raw ?? '').replace(/\r\n?/g, '\n').trim()
  if (!s) return { lead: [], rest: [], restChars: 0 }
  if (s.includes('\n')) {
    const paras = s.split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean)
    const lead = blocksOf(paras[0])
    const rest = paras.slice(1).flatMap(blocksOf)
    return { lead, rest, restChars: chars(rest) }
  }
  // 舊格式：一整段
  const ss = sentences(s)
  let n = 1
  if (ss.length > 1 && (ss[0] + ss[1]).length <= 80) n = 2
  const lead: DescBlock[] = [{ type: 'p', text: ss.slice(0, n).join('') }]
  const rest: DescBlock[] = []
  for (let i = n; i < ss.length; i += 2) rest.push({ type: 'p', text: ss.slice(i, i + 2).join('') })
  return { lead, rest, restChars: chars(rest) }
}
