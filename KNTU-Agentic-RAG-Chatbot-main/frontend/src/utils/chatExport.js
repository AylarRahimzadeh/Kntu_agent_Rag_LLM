// Chat export helpers (roadmap 1.1) — dependency-free and offline.
// Builds plain Markdown/text from the in-memory transcript so the student can
// keep, paste or print an answer without any backend change.

import { toPersianDigits } from './jalali'

const ROLE_LABEL = { user: 'پرسش', assistant: 'پاسخ' }

function sourceTitle(source) {
  return source.regulation_title || source.doc_name || 'منبع بدون عنوان'
}

function sourceLine(source, index) {
  const year = source.regulation_year ? ` (مصوب ${toPersianDigits(source.regulation_year)})` : ''
  const path = source.node_path ? ` — ${source.node_path}` : ''
  return `${toPersianDigits(index + 1)}. ${sourceTitle(source)}${year}${path}`
}

export function conversationToMarkdown(title, messages = []) {
  const lines = [`# ${title || 'گفتگوی هوشمند'}`, '']
  messages.forEach((message) => {
    const label = ROLE_LABEL[message.role] || 'پیام'
    lines.push(`## ${label}`, '', message.content || '', '')
    if (message.sources?.length) {
      lines.push('### منابع استنادی', '')
      message.sources.forEach((source, index) => {
        lines.push(sourceLine(source, index))
        if (source.excerpt) lines.push('', `> ${source.excerpt.replace(/\n/g, '\n> ')}`, '')
      })
      lines.push('')
    }
  })
  return lines.join('\n').trim() + '\n'
}

export function conversationToText(title, messages = []) {
  const lines = [title || 'گفتگوی هوشمند', '='.repeat(24), '']
  messages.forEach((message) => {
    const label = ROLE_LABEL[message.role] || 'پیام'
    lines.push(`[${label}]`, message.content || '', '')
    if (message.sources?.length) {
      lines.push('منابع:')
      message.sources.forEach((source, index) => lines.push(sourceLine(source, index)))
      lines.push('')
    }
  })
  return lines.join('\r\n')
}

export function safeFilename(name, fallback = 'chat') {
  const cleaned = String(name || '')
    .replace(/[\\/:*?"<>|]+/g, '-')
    .replace(/\s+/g, ' ')
    .trim()
  return cleaned || fallback
}

export function downloadTextFile(filename, content, mime = 'text/plain;charset=utf-8') {
  // A BOM keeps Persian text readable in Windows Notepad and older editors.
  const blob = new Blob([`\uFEFF${content}`], { type: mime })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  // Give the browser a tick to start the download before revoking.
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export async function copyText(text) {
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text)
    return
  }
  // Fallback for older/insecure contexts.
  const area = document.createElement('textarea')
  area.value = text
  area.setAttribute('readonly', '')
  area.style.position = 'fixed'
  area.style.opacity = '0'
  document.body.appendChild(area)
  area.select()
  document.execCommand('copy')
  area.remove()
}
