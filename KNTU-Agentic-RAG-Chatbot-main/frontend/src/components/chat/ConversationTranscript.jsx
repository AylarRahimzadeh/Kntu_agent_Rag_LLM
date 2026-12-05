import Num from '../ui/Num'
import Markdown from '../ui/Markdown'

/**
 * Print-only transcript (roadmap 1.1).
 *
 * The interactive chat column is `no-print`; this plain document is the only
 * thing rendered by `window.print()`, so PDF output is predictable and does
 * not depend on scroll position, collapsed cards or panel widths.
 */
export default function ConversationTranscript({ title, messages = [] }) {
  // Phase 3: never print empty/unknown assistant placeholders.
  const printable = messages.filter(
    (message) => message.role !== 'assistant' || (message.content || '').trim()
  )
  if (!printable.length) return null

  return (
    <article className="hidden print:block print-document" dir="rtl">
      <header className="mb-6 border-b border-black/20 pb-4">
        <h1 className="text-[20pt] font-bold">{title || 'گفتگوی هوشمند'}</h1>
        <p className="mt-1 text-[10pt]">
          سامانهٔ پاسخگویی آموزشی دانشگاه صنعتی خواجه نصیرالدین طوسی — خروجی گفتگو
        </p>
      </header>

      {printable.map((message, index) => (
        <section key={message.id ?? index} className="print-avoid-break mb-6">
          <h2 className="mb-2 text-[12pt] font-bold">
            {message.role === 'user' ? 'پرسش' : 'پاسخ'} <Num value={index + 1} />
          </h2>
          <div className="text-[11pt] leading-[1.9]">
            {message.role === 'assistant'
              ? <Markdown content={message.content || ''} />
              : <p className="whitespace-pre-wrap">{message.content}</p>}
          </div>

          {message.role === 'assistant' && message.sources?.length > 0 && (
            <div className="mt-3 border-t border-black/15 pt-2">
              <h3 className="mb-1 text-[10pt] font-bold">منابع استنادی</h3>
              <ol className="list-decimal space-y-1 pe-5 text-[9pt] leading-relaxed">
                {message.sources.map((source, sourceIndex) => (
                  <li key={sourceIndex}>
                    <span className="font-semibold">
                      {source.regulation_title || source.doc_name || 'منبع بدون عنوان'}
                    </span>
                    {source.regulation_year ? <> — مصوب <Num value={source.regulation_year} /></> : null}
                    {source.node_path ? <> — {source.node_path}</> : null}
                    {source.excerpt ? (
                      <span className="block text-[8.5pt]">{source.excerpt}</span>
                    ) : null}
                  </li>
                ))}
              </ol>
            </div>
          )}
        </section>
      ))}
    </article>
  )
}
