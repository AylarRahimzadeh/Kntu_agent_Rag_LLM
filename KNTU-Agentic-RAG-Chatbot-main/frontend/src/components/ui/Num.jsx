import { toPersianDigits } from '../../utils/jalali'

/**
 * Number renderer with an explicit locale policy (roadmap 0.1).
 *
 * - Default: Persian digits, isolated with <bdi> so counts and dates stay
 *   correct inside RTL sentences.
 * - `latin`: technical identifiers (student IDs, document IDs, emails, codes)
 *   that must stay in Latin digits and render left-to-right.
 *
 * Use this instead of ad-hoc `toPersianDigits()` calls or raw numbers in UI.
 */
export default function Num({ value, latin = false, className = '' }) {
  const text = latin ? String(value ?? '') : toPersianDigits(value)
  return (
    <bdi dir={latin ? 'ltr' : undefined} className={className}>
      {text}
    </bdi>
  )
}
