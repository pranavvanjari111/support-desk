import { useEffect, useRef, useState } from 'react'
import * as api from '../services/api'

export function useChat(customerId: string) {
  const [conversations, setConversations] = useState<api.Conversation[]>([])
  const [conversationId, setConversationId] = useState('')
  const [messages, setMessages] = useState<api.Message[]>([])
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [executionId, setExecutionId] = useState('')
  const [waiting, setWaiting] = useState(false)
  const source = useRef<EventSource | null>(null)

  const refresh = () => api.getConversations(customerId).then(setConversations)

  useEffect(() => {
    refresh().catch(() => setError('Couldn’t load your conversations.'))
    return () => source.current?.close()
  }, [customerId])

  async function open(id: string) {
    setConversationId(id); setExecutionId(''); setError(''); setMessages([])
    if (id) await api.getMessages(id).then(setMessages).catch(() => setError('Couldn’t load messages.'))
  }

  const local = (sender: api.Message['sender'], content: string): api.Message =>
    ({ _id: Math.random().toString(36).slice(2), sender, content, timestamp: new Date().toISOString() })

  async function send(text: string) {
    setBusy(true); setError(''); setDraft('')
    try {
      const id = conversationId || (await api.createConversation(customerId))._id
      setConversationId(id)
      const { execution_id } = await api.sendChat(id, customerId, text)
      setExecutionId(execution_id)
      setMessages(m => [...m, local('customer', text)])
      const es = new EventSource(`/api/executions/${execution_id}/stream`)
      source.current = es
      es.onmessage = e => {
        const event = JSON.parse(e.data)
        if (event.event_type === 'approval_requested') setWaiting(true)
        if (event.event_type === 'approval_completed') setWaiting(false)
        if (event.type === 'token') setDraft(d => d + event.text)
        if (event.type === 'done') {
          es.close(); setDraft(''); setBusy(false)
          setMessages(m => [...m, local('assistant', event.text)])
          refresh().catch(() => {})
        }
      }
      es.onerror = () => {
        if (es.readyState !== EventSource.CLOSED) return // the browser is reconnecting
        setBusy(false); setError('Connection lost. Reopen the conversation to see the reply.')
      }
    } catch (e) {
      setBusy(false)
      setError((e as Error).message === 'HTTP 409'
        ? 'This conversation is waiting on an approval or reply. Finish it in the activity panel.'
        : 'Your message wasn’t sent. Check the backend and try again.')
    }
  }

  return { waiting, executionId, conversations, conversationId, messages, draft, busy, error, open, send }
}
