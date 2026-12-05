import api from '../config/api'

export async function sendMessage(question, sessionId = null, agentMode = 'rag', retryOfTurnId = null) {
  const { data } = await api.post('/chat/query', {
    question,
    session_id: sessionId,
    agent_mode: agentMode,
    retry_of_turn_id: retryOfTurnId,
  })
  return data
}

function currentUsername() {
  try {
    return JSON.parse(localStorage.getItem('kntu_user') || '{}').username || ''
  } catch {
    return ''
  }
}

/**
 * Streaming chat. Opens an SSE stream on POST /chat/stream and invokes the
 * provided callbacks as events arrive:
 *   onMeta({ session_id, message_id, sources, agent_steps, mock })  — once, first
 *   onToken(text)                                                   — many
 *   onDone({ message_id, sources, answer, mock })                   — once, last
 *   onError({ detail })                                             — on failure
 *
 * Phase 7.4: `mock` is true when the turn was served by the built-in keyword
 * mock fallback (engine unreachable/unconfigured) — never a real grounded
 * answer. The caller must surface it (MockBanner + per-message badge).
 *
 * Uses fetch (not axios) because we need a readable body stream and a custom
 * X-Demo-User header. Pass an AbortSignal to cancel an in-flight stream.
 */
export async function streamMessage(
  question,
  sessionId,
  agentMode,
  { onMeta, onToken, onDone, onError, signal, retryOfTurnId = null } = {}
) {
  const resp = await fetch('/api/chat/stream', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-Demo-User': currentUsername(),
    },
    body: JSON.stringify({
      question,
      session_id: sessionId,
      agent_mode: agentMode,
      retry_of_turn_id: retryOfTurnId,
    }),
    signal,
  })

  if (resp.status === 401) {
    localStorage.removeItem('kntu_user')
    window.location.href = '/login'
    return
  }
  if (!resp.ok || !resp.body) {
    throw new Error(`stream failed: ${resp.status}`)
  }

  const reader = resp.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  // eslint-disable-next-line no-constant-condition
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    let sep
    while ((sep = buffer.indexOf('\n\n')) !== -1) {
      const frame = buffer.slice(0, sep).trim()
      buffer = buffer.slice(sep + 2)
      if (!frame.startsWith('data:')) continue
      const json = frame.slice(5).trim()
      if (!json) continue
      let evt
      try {
        evt = JSON.parse(json)
      } catch {
        continue
      }
      if (evt.type === 'meta') onMeta?.(evt)
      else if (evt.type === 'token') onToken?.(evt.text)
      else if (evt.type === 'done') onDone?.(evt)
      else if (evt.type === 'error') onError?.(evt)
    }
  }
}

export async function getSessions() {
  const { data } = await api.get('/chat/sessions')
  return data
}

export async function getMessages(sessionId) {
  const { data } = await api.get(`/chat/sessions/${sessionId}/messages`)
  return data
}

export async function renameSession(sessionId, title) {
  const { data } = await api.patch(`/chat/sessions/${sessionId}`, { title })
  return data
}

export async function deleteSession(sessionId) {
  await api.delete(`/chat/sessions/${sessionId}`)
}

export async function sendFeedback(messageId, value) {
  const { data } = await api.post(`/chat/messages/${messageId}/feedback`, { value })
  return data
}

export async function getSuggested() {
  const { data } = await api.get('/chat/suggested')
  return data
}

export async function getChatStats() {
  const { data } = await api.get('/chat/stats')
  return data
}

export async function getChatMode() {
  // Which answering core is live (feeds the chat-window mode badge).
  const { data } = await api.get('/chat/mode')
  return data
}
