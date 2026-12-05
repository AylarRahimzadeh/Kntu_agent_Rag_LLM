/**
 * GFM table parsing helpers shared by the Markdown renderer and the source
 * cards. Kept dependency-free and pure so they can be tested with plain Node.
 *
 * Supported subset (what RAG answers and retrieved chunks actually contain):
 *   | a | b |
 *   |:--|--:|
 *   | 1 | 2 |
 *
 * Escaped pipes (`\|`) stay inside a cell. The parser is deliberately
 * conservative: a table only starts when a pipe row is followed by a
 * separator row, so ordinary prose containing a pipe is never swallowed.
 */

const SEPARATOR_CELL = /^:?-{1,}:?$/

export function splitTableRow(row) {
  let text = String(row || '').trim()
  if (text.startsWith('|')) text = text.slice(1)
  if (text.endsWith('|') && !text.endsWith('\\|')) text = text.slice(0, -1)

  const cells = []
  let buffer = ''
  let escaped = false
  for (const char of text) {
    if (escaped) {
      buffer += char
      escaped = false
    } else if (char === '\\') {
      escaped = true
    } else if (char === '|') {
      cells.push(buffer.trim())
      buffer = ''
    } else {
      buffer += char
    }
  }
  cells.push(buffer.trim())
  return cells
}

export function isSeparatorRow(line) {
  const text = String(line || '').trim()
  if (!text.includes('|') || !text.includes('-')) return false
  const cells = splitTableRow(text)
  return cells.length > 0 && cells.every((cell) => SEPARATOR_CELL.test(cell))
}

export function isTableRow(line) {
  const text = String(line || '').trim()
  return text !== '' && text.includes('|') && !isSeparatorRow(text)
}

export function isTableStart(lines, index) {
  return (
    Array.isArray(lines) &&
    index >= 0 &&
    index + 1 < lines.length &&
    isTableRow(lines[index]) &&
    isSeparatorRow(lines[index + 1])
  )
}

function alignmentFor(separatorCell) {
  const cell = String(separatorCell || '').trim()
  const left = cell.startsWith(':')
  const right = cell.endsWith(':')
  if (left && right) return 'center'
  if (right) return 'left' // RTL: a right-aligned GFM column reads as left in LTR
  if (left) return 'right'
  return 'right'
}

export function parseTableBlock(lines) {
  if (!Array.isArray(lines) || lines.length < 2) return null
  if (!isTableRow(lines[0]) || !isSeparatorRow(lines[1])) return null

  const headers = splitTableRow(lines[0])
  if (!headers.length) return null
  const align = splitTableRow(lines[1]).map(alignmentFor)

  const rows = []
  for (const line of lines.slice(2)) {
    if (!line.trim() || isSeparatorRow(line)) continue
    if (!isTableRow(line)) break
    const cells = splitTableRow(line)
    if (!cells.some((cell) => cell !== '')) continue
    rows.push(cells)
  }

  const width = Math.max(headers.length, ...rows.map((row) => row.length), 1)
  return {
    headers: [...headers, ...Array(width - headers.length).fill('')],
    rows: rows.map((row) => [...row, ...Array(width - row.length).fill('')]),
    align: [...align, ...Array(width - align.length).fill('right')],
  }
}

/**
 * Split text into `{type:'text', content}` and `{type:'table', ...}` segments.
 * Used by source cards that render prose and tables with different components.
 */
export function splitTableBlocks(text) {
  const lines = String(text || '').replace(/\r\n/g, '\n').split('\n')
  const segments = []
  let textLines = []
  let i = 0

  const flushText = () => {
    if (!textLines.length) return
    const content = textLines.join('\n')
    if (content.trim()) segments.push({ type: 'text', content })
    textLines = []
  }

  while (i < lines.length) {
    if (isTableStart(lines, i)) {
      let end = i + 2
      while (end < lines.length && (isTableRow(lines[end]) || isSeparatorRow(lines[end]))) {
        end += 1
      }
      const table = parseTableBlock(lines.slice(i, end))
      if (table) {
        flushText()
        segments.push({ type: 'table', ...table })
        i = end
        continue
      }
    }
    textLines.push(lines[i])
    i += 1
  }
  flushText()
  return segments
}
