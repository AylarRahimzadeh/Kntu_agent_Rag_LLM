/**
 * Lightweight Markdown renderer — zero dependencies (intentional: keeps the
 * defense-day build free of network/install risk). Handles the subset the RAG
 * answers use: headings, bold/italic, inline + fenced code, ordered/unordered
 * lists, blockquotes, horizontal rules, links, paragraphs and GFM tables.
 */

import { isSeparatorRow, isTableRow, isTableStart, parseTableBlock } from '../../utils/markdownTable'

// Inline tokens: code, bold, italic, [text](url) links, and numeric citations
// like [۱] / [3] (digits-only, NOT followed by "(" so real links don't match).
const INLINE_RE = /(`[^`]+`)|(\*\*[^*]+\*\*)|(\*[^*\n]+\*)|(\[[^\]]+\]\([^)]+\))|(\[[۰-۹\d]+\](?!\())/g

const PERSIAN_DIGITS = '۰۱۲۳۴۵۶۷۸۹'

/** Parse a citation inner string (Persian or ASCII digits) to an integer. */
function citationNumber(inner) {
  const ascii = inner.replace(/[۰-۹]/g, (d) => PERSIAN_DIGITS.indexOf(d))
  const n = parseInt(ascii, 10)
  return Number.isFinite(n) ? n : null
}

function renderInline(text, keyPrefix, onCitation) {
  const nodes = []
  let last = 0
  let m
  let i = 0
  INLINE_RE.lastIndex = 0
  while ((m = INLINE_RE.exec(text)) !== null) {
    if (m.index > last) nodes.push(text.slice(last, m.index))
    const token = m[0]
    const key = `${keyPrefix}-${i++}`
    if (token.startsWith('**')) {
      nodes.push(<strong key={key}>{token.slice(2, -2)}</strong>)
    } else if (token.startsWith('`')) {
      nodes.push(<code key={key}>{token.slice(1, -1)}</code>)
    } else if (token.startsWith('[')) {
      const linkMatch = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(token)
      if (linkMatch) {
        nodes.push(
          <a key={key} href={linkMatch[2]} target="_blank" rel="noopener noreferrer">
            {linkMatch[1]}
          </a>
        )
      } else {
        // Numeric citation [i] → clickable chip when a handler is provided,
        // otherwise plain text (so non-chat usages render unchanged).
        const inner = token.slice(1, -1)
        const num = citationNumber(inner)
        if (onCitation && num != null) {
          nodes.push(
            <button
              key={key}
              type="button"
              onClick={() => onCitation(num)}
              title={`نمایش منبع ${inner}`}
              aria-label={`نمایش منبع ${inner}`}
              className="mx-0.5 inline-flex items-center justify-center rounded bg-kntu-navy/10 px-1 py-0.5 align-baseline text-xs font-bold leading-none text-kntu-navy transition-colors ui-hover-row dark:bg-kntu-navyLight/15 dark:text-kntu-navyLight"
            >
              {inner}
            </button>
          )
        } else {
          nodes.push(token)
        }
      }
    } else {
      nodes.push(<em key={key}>{token.slice(1, -1)}</em>)
    }
    last = m.index + token.length
  }
  if (last < text.length) nodes.push(text.slice(last))
  return nodes
}

function parseBlocks(src) {
  const lines = (src || '').replace(/\r\n/g, '\n').split('\n')
  const blocks = []
  let i = 0

  while (i < lines.length) {
    const line = lines[i]

    // fenced code block
    if (/^```/.test(line.trim())) {
      const code = []
      i++
      while (i < lines.length && !/^```/.test(lines[i].trim())) {
        code.push(lines[i])
        i++
      }
      i++ // closing fence
      blocks.push({ type: 'code', content: code.join('\n') })
      continue
    }

    // horizontal rule
    if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      blocks.push({ type: 'hr' })
      i++
      continue
    }

    // GFM table: a pipe row followed by a separator row. Checked before
    // headings/lists/paragraphs so the rows are never guessed as prose.
    if (isTableStart(lines, i)) {
      let end = i + 2
      while (
        end < lines.length &&
        (isTableRow(lines[end]) || isSeparatorRow(lines[end]))
      ) {
        end += 1
      }
      const table = parseTableBlock(lines.slice(i, end))
      if (table) {
        blocks.push({ type: 'table', table })
        i = end
        continue
      }
    }

    // heading
    const h = /^(#{1,3})\s+(.*)$/.exec(line)
    if (h) {
      blocks.push({ type: 'heading', level: h[1].length, content: h[2] })
      i++
      continue
    }

    // blockquote (consecutive >)
    if (/^\s*>\s?/.test(line)) {
      const quote = []
      while (i < lines.length && /^\s*>\s?/.test(lines[i])) {
        quote.push(lines[i].replace(/^\s*>\s?/, ''))
        i++
      }
      blocks.push({ type: 'quote', content: quote.join(' ') })
      continue
    }

    // unordered list
    if (/^\s*[-*]\s+/.test(line)) {
      const items = []
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*]\s+/, ''))
        i++
      }
      blocks.push({ type: 'ul', items })
      continue
    }

    // ordered list
    if (/^\s*\d+\.\s+/.test(line)) {
      const items = []
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+\.\s+/, ''))
        i++
      }
      blocks.push({ type: 'ol', items })
      continue
    }

    // blank line
    if (line.trim() === '') {
      i++
      continue
    }

    // paragraph (gather consecutive non-structural lines)
    const para = [line]
    i++
    while (
      i < lines.length &&
      lines[i].trim() !== '' &&
      !/^(#{1,3}\s|\s*[-*]\s|\s*\d+\.\s|\s*>\s?|```)/.test(lines[i]) &&
      !/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(lines[i]) &&
      !isTableStart(lines, i)
    ) {
      para.push(lines[i])
      i++
    }
    blocks.push({ type: 'p', content: para.join(' ') })
  }

  return blocks
}

export function MarkdownTable({ table, onCitation, keyPrefix = 't', compact = false }) {
  if (!table || !Array.isArray(table.headers) || table.headers.length === 0) {
    return null
  }
  const align = Array.isArray(table.align) ? table.align : []
  const rows = Array.isArray(table.rows) ? table.rows : []
  const cellPadding = compact ? 'px-2 py-1' : 'px-2.5 py-1.5'

  return (
    <div
      className={`my-3 max-w-full overflow-x-auto rounded-lg border border-kntu-gray-200 dark:border-night-border ${
        compact ? 'my-1.5' : ''
      }`}
    >
      <table
        dir="rtl"
        aria-label="جدول"
        className={`min-w-full border-collapse ${compact ? 'text-xs' : 'text-sm'}`}
      >
        <thead className="bg-kntu-gray-100 dark:bg-night-800">
          <tr>
            {table.headers.map((cell, index) => (
              <th
                key={index}
                scope="col"
                style={{ textAlign: align[index] || 'right' }}
                className={`border-b border-kntu-gray-200 font-bold text-kntu-gray-900 dark:border-night-border dark:text-night-text ${cellPadding}`}
              >
                {renderInline(
                  cell || `ستون ${index + 1}`,
                  `${keyPrefix}-h-${index}`,
                  onCitation,
                )}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, rowIndex) => (
            <tr
              key={rowIndex}
              className="odd:bg-white even:bg-kntu-gray-50 dark:odd:bg-night-850 dark:even:bg-night-900"
            >
              {table.headers.map((_, cellIndex) => (
                <td
                  key={cellIndex}
                  style={{ textAlign: align[cellIndex] || 'right' }}
                  className={`border-b border-kntu-gray-100 align-top text-kntu-gray-800 last:border-b-0 dark:border-night-border dark:text-night-text ${cellPadding}`}
                >
                  {renderInline(
                    row?.[cellIndex] || '',
                    `${keyPrefix}-r-${rowIndex}-${cellIndex}`,
                    onCitation,
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function Markdown({ content, className = '', onCitation }) {
  // Keep a citation chip glued to the word before it, so `[۱]` never wraps
  // onto a line by itself (common with long Persian sentences at 15px).
  const source = String(content || '').replace(/ +(\[[۰-۹\d]+\](?!\())/g, '\u00A0$1')
  const blocks = parseBlocks(source)

  return (
    <div className={`md-content ${className}`}>
      {blocks.map((b, idx) => {
        switch (b.type) {
          case 'heading': {
            const Tag = `h${b.level}`
            return <Tag key={idx}>{renderInline(b.content, `h${idx}`, onCitation)}</Tag>
          }
          case 'hr':
            return <hr key={idx} />
          case 'code':
            return (
              <pre key={idx}>
                <code>{b.content}</code>
              </pre>
            )
          case 'quote':
            return <blockquote key={idx}>{renderInline(b.content, `q${idx}`, onCitation)}</blockquote>
          case 'ul':
            return (
              <ul key={idx}>
                {b.items.map((it, j) => (
                  <li key={j}>{renderInline(it, `ul${idx}-${j}`, onCitation)}</li>
                ))}
              </ul>
            )
          case 'ol':
            return (
              <ol key={idx}>
                {b.items.map((it, j) => (
                  <li key={j}>{renderInline(it, `ol${idx}-${j}`, onCitation)}</li>
                ))}
              </ol>
            )
          case 'table':
            return (
              <MarkdownTable
                key={idx}
                table={b.table}
                onCitation={onCitation}
                keyPrefix={`t${idx}`}
              />
            )
          default:
            return <p key={idx}>{renderInline(b.content, `p${idx}`, onCitation)}</p>
        }
      })}
    </div>
  )
}
