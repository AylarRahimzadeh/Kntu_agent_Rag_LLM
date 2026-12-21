import { createContext, useContext, useState, useCallback, useRef } from 'react'
import * as chatService from '../services/chatService'

const ChatContext = createContext(null)

export function ChatProvider({ children }) {
  const [messages, setMessages] = useState([])
  const [isLoading, setIsLoading] = useState(false)
  const [streamingId, setStreamingId] = useState(null)
  const [currentSessionId, setCurrentSessionId] = useState(null)
  const [sessions, setSessions] = useState([])
  // Multi-agent / quick-answer modes were retired — the app always uses the
  // single agentic pipeline ("rag").
  const [agentMode] = useState('rag')
  const [pendingMode, setPendingMode] = useState(null)
  const [suggested, setSuggested] = useState([])
  // Answering core reported by the backend (Agentic V2 vs classic pipeline).
  // Shared here so the conversation header and the input bar never disagree.
  const [chatMode, setChatMode] = useState(null)
  const streamAbort = useRef(null)   // aborts an in-flight stream on navigation

  const _cancelStream = useCallback(() => {
    if (streamAbort.current) {
      streamAbort.current.abort()
      streamAbort.current = null
    }
  }, [])

  const loadSession = useCallback(async (sessionId) => {
    _cancelStream()
    setStreamingId(null)
    setIsLoading(true)
    try {
      const msgs = await chatService.getMessages(sessionId)
      setMessages(msgs.map((m) => ({
        ...m,
        status: m.turn_status || (m.role === 'assistant' ? 'complete' : undefined),
        streaming: false,
      })))
      setCurrentSessionId(sessionId)
    } finally {
      setIsLoading(false)
    }
  }, [_cancelStream])

  const startNewSession = useCallback(() => {
    _cancelStream()
    setMessages([])
    setCurrentSessionId(null)
    setStreamingId(null)
  }, [_cancelStream])

  const _ask = useCallback(async (question, { sessionId, mode, appendUser, retryOfTurnId = null }) => {
    if (appendUser) {
      const userMsg = {
        id: 'u-' + Date.now(),
        role: 'user',
        content: question,
        created_at: new Date().toISOString(),
      }
      setMessages((prev) => [...prev, userMsg])
    }

    _cancelStream()
    const controller = new AbortController()
    streamAbort.current = controller

    // Create the assistant bubble immediately so the live stage-stepper shows
    // from the very first moment (phase: retrieving → synthesizing → streaming).
    // The id is a temporary client id until the server's message_id arrives.
    const tempId = 'a-' + Date.now()
    let assistantId = tempId
    let firstToken = false
    let resolvedSession = sessionId

    setMessages((prev) => [
      ...prev,
      {
        id: tempId,
        role: 'assistant',
        content: '',
        sources: null,
        agent_mode: mode,
        agent_steps: null,
        feedback: null,
        mock: false,   // Phase 7.4: set from the SSE meta/done frames
        truncated: false, // PE-T24: set from the SSE done frame
        attachments: [],
        form_offers: [],
        turn_id: null,
        status: 'pending',
        streaming: true,
        phase: 'retrieving',
        created_at: new Date().toISOString(),
      },
    ])
    setIsLoading(true)
    setPendingMode(mode)
    setStreamingId(tempId)

    try {
      await chatService.streamMessage(question, sessionId, mode, {
        signal: controller.signal,
        retryOfTurnId,
        onMeta: (evt) => {
          if (controller.signal.aborted) return
          resolvedSession = evt.session_id
          assistantId = evt.message_id ?? tempId
          setCurrentSessionId(evt.session_id)
          // Swap the temp id for the server id and move to the synthesis phase.
          setMessages((prev) =>
            prev.map((m) =>
              m.id === tempId
                ? {
                    ...m,
                    id: assistantId,
                    turn_id: evt.turn_id ?? null,
                    status: evt.status || 'streaming',
                    sources: evt.sources,
                    agent_steps: evt.agent_steps,
                    mock: evt.mock === true,
                    phase: 'synthesizing',
                  }
                : m
            )
          )
          setIsLoading(false)
          setPendingMode(null)
          setStreamingId(assistantId)
        },
        onToken: (text) => {
          if (controller.signal.aborted) return
          // First token → stop the synthesis spinner, begin streaming text.
          const enteringStream = !firstToken
          firstToken = true
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId
                ? {
                    ...m,
                    content: m.content + text,
                    phase: enteringStream ? 'streaming' : m.phase,
                  }
                : m
            )
          )
        },
        onDone: (evt) => {
          if (controller.signal.aborted) return
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId
                ? {
                    ...m,
                    streaming: false,
                    phase: 'done',
                    status: (evt && evt.status) || 'complete',
                    ...(evt && evt.turn_id != null ? { turn_id: evt.turn_id } : {}),
                    // Agentic pipeline: the cited-only sources arrive on done
                    // (empty array = hide the card), and the canonical answer
                    // text may have renumbered [i] markers to match the
                    // filtered cards — swap both in. Stable pipeline sends
                    // null/undefined → keep the streamed state.
                    ...(evt && evt.sources != null ? { sources: evt.sources } : {}),
                    ...(evt && evt.answer != null ? { content: evt.answer } : {}),
                    ...(evt && evt.mock != null ? { mock: evt.mock === true } : {}),
                    ...(evt && evt.truncated != null ? { truncated: evt.truncated === true } : {}),
                    ...(evt && evt.finish_reason != null ? { finish_reason: evt.finish_reason } : {}),
                    ...(evt && evt.attachments != null ? { attachments: evt.attachments } : {}),
                    ...(evt && evt.form_offers != null ? { form_offers: evt.form_offers } : {}),
                  }
                : m
            )
          )
          setStreamingId(null)
          chatService.getSessions().then(setSessions).catch(() => {})
        },
        onError: (evt) => {
          if (controller.signal.aborted) return
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantId
                ? {
                    ...m,
                    content: m.content || evt.detail || 'خطا',
                    streaming: false,
                    phase: 'done',
                    status: evt.status || 'failed',
                    ...(evt && evt.turn_id != null ? { turn_id: evt.turn_id } : {}),
                  }
                : m
            )
          )
          setStreamingId(null)
        },
      })
      return resolvedSession
    } catch (e) {
      if (controller.signal.aborted) return resolvedSession   // user navigated away
      // Drop the placeholder bubble on a hard failure so a dead turn isn't left.
      setMessages((prev) => prev.filter((m) => m.id !== assistantId && m.id !== tempId))
      setStreamingId(null)
      throw e
    } finally {
      setIsLoading(false)
      setPendingMode(null)
      if (streamAbort.current === controller) streamAbort.current = null
    }
  }, [_cancelStream])

  const sendMessage = useCallback(
    (question) => _ask(question, { sessionId: currentSessionId, mode: agentMode, appendUser: true }),
    [_ask, currentSessionId, agentMode]
  )

  // Roadmap 1.1: "ویرایش و ارسال دوباره". The backend has no message-edit
  // endpoint, so we truncate the visible turn locally (the edited question and
  // everything after it) and ask again in the same session. A reload shows the
  // server's original history, which is expected until an API exists.
  const editAndResend = useCallback(
    (messageId, newText) => {
      const text = String(newText || '').trim()
      if (!text) return Promise.resolve(currentSessionId)
      setMessages((prev) => {
        const index = prev.findIndex((message) => message.id === messageId)
        return index === -1 ? prev : prev.slice(0, index)
      })
      return _ask(text, { sessionId: currentSessionId, mode: agentMode, appendUser: true })
    },
    [_ask, currentSessionId, agentMode]
  )

  // Roadmap 1.1: real "stop generating". Aborts the fetch stream, keeps the
  // partial answer and marks it as stopped (so it is not mistaken for a full
  // grounded answer).
  const stopGeneration = useCallback(() => {
    if (!streamAbort.current) return
    streamAbort.current.abort()
    streamAbort.current = null
    const id = streamingId
    if (id != null) {
      setMessages((prev) =>
        prev.map((message) =>
          message.id === id
            ? { ...message, streaming: false, phase: 'done', stopped: true, status: 'cancelled' }
            : message
        )
      )
    }
    setStreamingId(null)
    setIsLoading(false)
    setPendingMode(null)
    chatService.getSessions().then(setSessions).catch(() => {})
  }, [streamingId])

  const regenerate = useCallback(() => {
    const lastUser = [...messages].reverse().find((m) => m.role === 'user')
    if (!lastUser) return Promise.resolve(currentSessionId)
    const lastAssistant = [...messages]
      .reverse()
      .find((m) => m.role === 'assistant' && m.turn_id != null)
    return _ask(lastUser.content, {
      sessionId: currentSessionId,
      mode: agentMode,
      appendUser: false,
      retryOfTurnId: lastAssistant?.turn_id ?? null,
    })
  }, [_ask, messages, currentSessionId, agentMode])

  const loadSessions = useCallback(async () => {
    const data = await chatService.getSessions()
    setSessions(data)
  }, [])

  const renameSession = useCallback(async (id, title) => {
    const updated = await chatService.renameSession(id, title)
    setSessions((prev) => prev.map((s) => (s.id === id ? { ...s, title: updated.title } : s)))
    return updated
  }, [])

  const deleteSession = useCallback(async (id) => {
    await chatService.deleteSession(id)
    setSessions((prev) => prev.filter((s) => s.id !== id))
  }, [])

  const setFeedback = useCallback(async (messageId, value) => {
    const target = messages.find((m) => m.id === messageId)
    const status = target?.status || target?.turn_status || 'complete'
    if (!target || status !== 'complete' || !(target.content || '').trim()) return
    setMessages((prev) =>
      prev.map((m) => (m.id === messageId ? { ...m, feedback: m.feedback === value ? null : value } : m))
    )
    try {
      await chatService.sendFeedback(messageId, value)
    } catch { /* optimistic; ignore */ }
  }, [messages])

  const loadSuggested = useCallback(async () => {
    try {
      setSuggested(await chatService.getSuggested())
    } catch { /* ignore */ }
  }, [])

  const loadChatMode = useCallback(async () => {
    try {
      setChatMode(await chatService.getChatMode())
    } catch { /* badge simply stays hidden */ }
  }, [])

  return (
    <ChatContext.Provider
      value={{
        messages, isLoading, streamingId, currentSessionId, sessions,
        agentMode, pendingMode, suggested, chatMode,
        sendMessage, regenerate, editAndResend, stopGeneration,
        loadSession, startNewSession, loadSessions, renameSession, deleteSession,
        setFeedback, loadSuggested, loadChatMode,
      }}
    >
      {children}
    </ChatContext.Provider>
  )
}

export function useChat() {
  return useContext(ChatContext)
}
