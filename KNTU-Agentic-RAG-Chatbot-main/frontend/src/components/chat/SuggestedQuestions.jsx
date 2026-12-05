import { SparklesIcon } from '@heroicons/react/24/outline'
import { motion } from 'motion/react'
import { usePrefersReducedMotion } from '../../hooks/usePrefersReducedMotion'

export default function SuggestedQuestions({ questions = [], onPick, max }) {
  const reduceMotion = usePrefersReducedMotion()
  // Support both raw string arrays and response objects { questions, prompts } or array of prompt items
  let items = []
  if (Array.isArray(questions)) {
    items = questions
  } else if (questions && typeof questions === 'object') {
    items = questions.prompts?.length ? questions.prompts : questions.questions || []
  }
  if (max) items = items.slice(0, max)

  if (!items.length) return null

  // Roadmap 0.5: stagger is capped at 360ms (like MotionCard), so a longer
  // prompt list never keeps the page animating. Reduced motion removes it.
  const itemVariants = {
    hidden: { opacity: 0, y: 12 },
    visible: (i = 0) => ({
      opacity: 1,
      y: 0,
      transition: {
        duration: 0.22,
        delay: reduceMotion ? 0 : Math.min(i * 0.06, 0.36),
        ease: [0.22, 1, 0.36, 1],
      },
    }),
  }

  return (
    <div className="w-full max-w-2xl mx-auto">
      <div className="flex items-center gap-2 justify-center text-kntu-gray-600 dark:text-night-muted text-xs mb-3">
        <SparklesIcon className="h-4 w-4 text-kntu-navy dark:text-kntu-navyLight" aria-hidden="true" />
        <span>پرسش‌های پیشنهادی — برای ارسال روی کارت کلیک کنید</span>
      </div>
      <motion.div
        initial="hidden"
        animate="visible"
        className="grid grid-cols-1 sm:grid-cols-2 gap-2.5"
      >
        {items.map((item, i) => {
          const text = typeof item === 'string' ? item : item.prompt_text || item.title || ''
          const category = typeof item === 'object' ? item.category : null

          return (
            <motion.button
              key={item.id || i}
              custom={i}
              variants={itemVariants}
              whileHover={{ y: -2, transition: { duration: 0.18, ease: [0.22, 1, 0.36, 1] } }}
              whileTap={{ scale: 0.98 }}
              onClick={() => onPick?.(text)}
              className="group flex min-h-[76px] flex-col justify-between gap-2 rounded-xl border border-border bg-surface px-4 py-3 text-start text-body leading-relaxed text-ink ui-hover-border ui-hover-shadow"
            >
              <span className="font-medium transition-colors group-hover:text-kntu-navy dark:group-hover:text-kntu-navyLight">
                {text}
              </span>
              {category && (
                <span className="self-start rounded-md bg-surfaceMuted px-2 py-0.5 text-meta text-muted">
                  {category}
                </span>
              )}
            </motion.button>
          )
        })}
      </motion.div>
    </div>
  )
}
