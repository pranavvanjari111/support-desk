import { useEffect, useRef, useState } from 'react'
import { Plus, Send } from 'lucide-react'
import { useChat } from '../../hooks/useChat'

const SUGGESTIONS = ['Where is my order?', 'What is your refund policy?', 'I was charged twice.',
  'I want to cancel my order.']

function Bubble({ mine, text, time }: { mine: boolean; text: string; time?: string }) {
  return (
    <div className={`flex flex-col ${mine ? 'items-end' : 'items-start'}`}>
      <p className={`max-w-[85%] whitespace-pre-wrap break-words rounded-lg px-3 py-2 ${mine ? 'bg-teal-700 text-white' : 'bg-slate-100'}`}>{text}</p>
      {time && <time className="mt-1 text-xs text-slate-400">
        {new Date(time).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</time>}
    </div>
  )
}

type Props = { customerId: string; onContext: (conversationId: string, executionId: string) => void }

export default function Chat({ customerId, onContext }: Props) {
  const c = useChat(customerId)
  const [text, setText] = useState('')
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest' }) }, [c.messages, c.draft, c.busy])

  useEffect(() => { onContext(c.conversationId, c.executionId) }, [c.conversationId, c.executionId])

  function submit(value = text) {
    if (!value.trim() || c.busy) return
    setText('')
    c.send(value.trim())
  }

  return (
    <section className="flex h-[75vh] min-h-0 flex-col border-slate-200 bg-white lg:h-auto lg:border-r">
      <div className="flex items-center gap-2 border-b border-slate-200 px-4 py-2">
        <h2 className="mr-auto font-medium">AI support assistant <span className="ml-1 text-xs text-teal-700">● Available</span></h2>
        <select aria-label="Conversation history" value={c.conversationId} disabled={c.busy}
          onChange={e => c.open(e.target.value)} className="max-w-40 rounded border border-slate-300 px-2 py-1">
          <option value="">New conversation</option>
          {c.conversations.map(x => <option key={x._id} value={x._id}>{x.title}</option>)}
        </select>
        <button onClick={() => c.open('')} disabled={c.busy} aria-label="New conversation"
          className="rounded border border-slate-300 p-1.5 disabled:opacity-40"><Plus size={16} /></button>
      </div>
      <div className="flex-1 space-y-3 overflow-y-auto p-4" aria-live="polite">
        {!c.messages.length && !c.busy && (
          <div className="flex flex-col items-start gap-2">
            <p className="text-slate-500">How can we help? Try one of these.</p>
            {SUGGESTIONS.map(s => <button key={s} onClick={() => submit(s)}
              className="rounded-lg border border-slate-200 px-3 py-2 hover:bg-slate-50">{s}</button>)}
          </div>
        )}
        {c.messages.map(m => <Bubble key={m._id} mine={m.sender === 'customer'} text={m.content} time={m.timestamp} />)}
        {c.busy && <Bubble mine={false} text={c.draft || (c.waiting ? 'Waiting for a team member to approve this.' : 'Working on it…')} />}
        <div ref={end} />
      </div>
      {c.error && <p role="alert" className="bg-red-50 px-4 py-2 text-red-700">{c.error}</p>}
      <div className="flex gap-2 border-t border-slate-200 p-3">
        <textarea aria-label="Message" rows={2} value={text} maxLength={2000}
          placeholder="Type your message" onChange={e => setText(e.target.value)}
          onKeyDown={e => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit() }
          }}
          className="flex-1 resize-none rounded-lg border border-slate-300 px-3 py-2" />
        <button onClick={() => submit()} disabled={c.busy || !text.trim()} aria-label="Send"
          className="rounded-lg bg-teal-700 px-4 text-white disabled:opacity-40"><Send size={16} /></button>
      </div>
    </section>
  )
}
