import { useEffect, useRef, useState } from 'react'
import { normalizeCommandText } from '../utils/commands'
import * as documentService from '../services/documentService'
import { getPrompts, getUsers } from '../services/adminService'
import { listAnnouncements } from '../services/announcementService'

// Roadmap 4.2 — admin-only cross-entity search for the Command Palette.
// Existing list endpoints are reused as-is: documents accepts `search`, the
// other three are filtered client-side on the response. No new endpoint.

export const GLOBAL_SEARCH_MIN_LENGTH = 2
export const GLOBAL_SEARCH_GROUP_LIMIT = 5
export const GLOBAL_SEARCH_TOTAL_LIMIT = 20
const DEBOUNCE_MS = 300

const EMPTY_RESULTS = {
  documents: [],
  users: [],
  faqs: [],
  announcements: [],
}

function asList(payload, key) {
  if (Array.isArray(payload)) return payload
  if (payload && Array.isArray(payload[key])) return payload[key]
  if (payload && Array.isArray(payload.items)) return payload.items
  return []
}

function matchesQuery(query, values) {
  const tokens = query.split(' ').filter(Boolean)
  if (!tokens.length) return true
  const haystack = normalizeCommandText(values.filter(Boolean).join(' '))
  return tokens.every((token) => haystack.includes(token))
}

function takeGroups(results) {
  let remaining = GLOBAL_SEARCH_TOTAL_LIMIT
  const take = (list) => {
    const picked = list.slice(0, Math.min(GLOBAL_SEARCH_GROUP_LIMIT, Math.max(remaining, 0)))
    remaining -= picked.length
    return picked
  }
  return {
    documents: take(results.documents),
    users: take(results.users),
    faqs: take(results.faqs),
    announcements: take(results.announcements),
  }
}

/**
 * debounce + abort + sequence-guarded entity search.
 *
 *   const search = useGlobalSearch({ query, role, enabled: open })
 *   search.results.documents / .users / .faqs / .announcements
 *   search.loading / search.error / search.active
 *
 * Previous results stay on screen while a new query is loading so the list does
 * not flicker. A stale response can never overwrite a newer one.
 */
export default function useGlobalSearch({ query = '', role, enabled = true } = {}) {
  const normalizedQuery = normalizeCommandText(query)
  const active =
    Boolean(enabled) &&
    role === 'admin' &&
    normalizedQuery.length >= GLOBAL_SEARCH_MIN_LENGTH

  const [state, setState] = useState({
    results: EMPTY_RESULTS,
    loading: false,
    error: false,
  })
  const seqRef = useRef(0)
  const controllerRef = useRef(null)
  const timerRef = useRef(null)

  useEffect(() => {
    if (timerRef.current) {
      clearTimeout(timerRef.current)
      timerRef.current = null
    }

    if (!active) {
      // Clearing the query, closing the palette or a non-admin role must stop
      // the in-flight request immediately and drop every entity result.
      seqRef.current += 1
      controllerRef.current?.abort()
      controllerRef.current = null
      setState((previous) => {
        if (
          !previous.loading &&
          !previous.error &&
          previous.results === EMPTY_RESULTS
        ) {
          return previous
        }
        return { results: EMPTY_RESULTS, loading: false, error: false }
      })
      return undefined
    }

    // Every keystroke invalidates the previous request before the debounce, so
    // a late answer cannot land between the keypress and the next request.
    seqRef.current += 1
    const requestId = seqRef.current
    controllerRef.current?.abort()
    controllerRef.current = null

    // Keep the old rows visible and only show the small status line.
    setState((previous) => ({ ...previous, loading: true, error: false }))

    timerRef.current = setTimeout(async () => {
      timerRef.current = null
      const controller = new AbortController()
      controllerRef.current = controller

      const [documents, users, faqs, announcements] = await Promise.allSettled([
        documentService.listDocuments(
          { search: normalizedQuery, page: 1, page_size: GLOBAL_SEARCH_GROUP_LIMIT },
          { signal: controller.signal }
        ),
        getUsers({ signal: controller.signal }),
        getPrompts({ signal: controller.signal }),
        listAnnouncements({ signal: controller.signal }),
      ])

      if (controller.signal.aborted || requestId !== seqRef.current) return

      const next = {
        // The documents endpoint already applies `search` server-side and keeps
        // its own relevance order, so do not re-sort or re-filter it here.
        documents:
          documents.status === 'fulfilled'
            ? asList(documents.value, 'documents')
            : [],
        users:
          users.status === 'fulfilled'
            ? asList(users.value, 'users').filter((user) =>
                matchesQuery(normalizedQuery, [
                  user.name,
                  user.username,
                  user.faculty,
                  user.id_code,
                ])
              )
            : [],
        faqs:
          faqs.status === 'fulfilled'
            ? asList(faqs.value, 'prompts').filter((faq) =>
                matchesQuery(normalizedQuery, [faq.prompt_text, faq.category])
              )
            : [],
        announcements:
          announcements.status === 'fulfilled'
            ? asList(announcements.value, 'announcements').filter((item) =>
                matchesQuery(normalizedQuery, [
                  item.title,
                  item.content,
                  item.badge_text,
                ])
              )
            : [],
      }

      setState({
        results: takeGroups(next),
        loading: false,
        error: [documents, users, faqs, announcements].some(
          (result) => result.status === 'rejected'
        ),
      })
    }, DEBOUNCE_MS)

    return () => {
      if (timerRef.current) {
        clearTimeout(timerRef.current)
        timerRef.current = null
      }
    }
  }, [active, normalizedQuery])

  useEffect(
    () => () => {
      controllerRef.current?.abort()
    },
    []
  )

  return {
    ...state,
    active,
    normalizedQuery,
    minLength: GLOBAL_SEARCH_MIN_LENGTH,
  }
}
