import { useEffect, useState } from 'react'
import { Activity as Icon } from 'lucide-react'
import { Activity, getRuns, Run, watch } from '../../services/stream'

const AGENTS = { supervisor: 'Supervisor', knowledge: 'Knowledge', order: 'Order management',
  payment: 'Payment and refund', escalation: 'Escalation' } as Record<string, string>
const COLORS: Record<string, string> = { running: 'bg-blue-50 text-blue-700',
  completed: 'bg-teal-50 text-teal-700', failed: 'bg-red-50 text-red-700', 'awaiting approval': 'bg-amber-100 text-amber-800' }

const Badge = ({ status }: { status: string }) =>
  <span className={`rounded px-1.5 py-0.5 text-xs ${COLORS[status] ?? 'bg-slate-100 text-slate-500'}`}>{status}</span>

export default function Monitor({ conversationId, executionId }: { conversationId: string; executionId: string }) {
  const [runs, setRuns] = useState<Run[]>([])
  const [picked, setPicked] = useState('')
  const [events, setEvents] = useState<Activity[]>([])
  const [done, setDone] = useState(false)
  const [, tick] = useState(0)
  const id = picked || executionId || runs[0]?._id || ''

  useEffect(() => { setPicked('') }, [conversationId, executionId])
  useEffect(() => {
    let stale = false
    if (!conversationId) setRuns([])
    else getRuns(conversationId).then(r => { if (!stale) setRuns(r) }).catch(() => {})
    return () => { stale = true }
  }, [conversationId, executionId, done])
  useEffect(() => {
    setEvents([]); setDone(false)
    if (!id) return
    return watch(id, e => setEvents(list =>
      list.some(x => x.event_id === e.event_id) ? list : [...list, e]), () => setDone(true))
  }, [id])
  useEffect(() => {
    if (!id || done) return
    const timer = setInterval(() => tick(n => n + 1), 500) // clock only
    return () => clearInterval(timer)
  }, [id, done])

  const end = events.find(e => e.event_type === 'execution_completed')
  const gate = [...events].reverse().find(e => e.event_type.startsWith('approval_'))
  const pending = gate?.event_type === 'approval_requested' ? gate : undefined
  const status = end?.status ?? (pending ? 'awaiting approval' : id ? 'running' : 'idle')
  const [sending, setSending] = useState('')
  async function decide(choice: 'approve' | 'reject') {
    setSending(pending!.event_id)
    const res = await fetch(`/api/executions/${id}/${choice}`, { method: 'POST' }).catch(() => null)
    if (!res?.ok) setSending('')
  }
  const start = events[0] && Date.parse(events[0].timestamp)
  const seconds = start ? (((end ? Date.parse(end.timestamp) : Date.now()) - start) / 1000).toFixed(1) : '0.0'
  const last = (name: string, type: string) => events.map(e => e.agent_name === name && e.event_type === type).lastIndexOf(true)
  const active = end ? undefined : Object.keys(AGENTS).slice(1).find(a => last(a, 'agent_started') > last(a, 'agent_completed'))
  const intent = [...events].reverse().find(e => e.intent)?.intent
  const selected = [...new Set(events.flatMap(e => e.selected ?? []))]
  const agentStatus = (a: string) => {
    const mine = events.filter(e => e.agent_name === a)
    if (!mine.length) return 'not invoked'
    if (a === 'supervisor') return status
    if (a === active) return 'running'
    return [...mine].reverse().find(e => e.event_type === 'agent_completed')?.status ?? 'failed'
  }
  // A finished tool call replaces its "running" row.
  const finished = new Set(events.filter(e => e.event_type === 'tool_completed').map(e => e.call_id))
  const timeline = events.filter(e => e.event_type !== 'tool_called' || !finished.has(e.call_id))

  // A "started" row stops showing as running once that agent has moved on.
  const rowStatus = (e: Activity) => e.status === 'running' &&
    (end || pending || events.slice(events.indexOf(e) + 1).some(x => x.agent_name === e.agent_name))
    ? 'completed' : e.status

  return (
    <section className="flex h-[75vh] min-h-0 flex-col bg-white lg:h-auto">
      <div className="flex items-center gap-2 border-b border-slate-200 px-4 py-2">
        <h2 className="mr-auto flex items-center gap-2 font-medium"><Icon size={16} /> Agent activity</h2>
        <select aria-label="Execution history" value={id} onChange={e => setPicked(e.target.value)}
          className="max-w-52 rounded border border-slate-300 px-2 py-1">
          {!id && <option value="">No runs yet</option>}
          {id && !runs.some(r => r._id === id) && <option value={id}>Current run</option>}
          {runs.map(r => <option key={r._id} value={r._id}>{r.user_message.slice(0, 40)}</option>)}
        </select>
      </div>
      {!id ? <p className="m-auto p-4 text-slate-500">Send a message to watch the agents work.</p> : (
        <div className="flex-1 overflow-y-auto">
          <dl className="grid grid-cols-2 gap-3 border-b border-slate-200 p-4 sm:grid-cols-5">
            {([['Status', <Badge status={status} />], ['Active agent', active ? AGENTS[active] : end || pending ? 'None' : 'Supervisor'],
              ['Intent', intent ?? 'Pending'], ['Delegated to', selected.map(a => AGENTS[a]).join(', ') || 'None'],
              ['Duration', `${seconds}s`]] as const).map(([label, value]) =>
              <div key={label}><dt className="text-xs text-slate-500">{label}</dt><dd>{value}</dd></div>)}
          </dl>
          {pending && (
            <div role="alert" className="border-b border-amber-200 bg-amber-50 p-4">
              <p className="font-medium">Approve this action?</p>
              <pre className="my-2 overflow-x-auto text-xs">{JSON.stringify(pending.input, null, 2)}</pre>
              <div className="flex gap-2">
                <button disabled={sending === pending.event_id} onClick={() => decide('approve')}
                  className="rounded bg-teal-700 px-3 py-1.5 text-white disabled:opacity-40">Approve</button>
                <button disabled={sending === pending.event_id} onClick={() => decide('reject')}
                  className="rounded border border-slate-300 bg-white px-3 py-1.5 disabled:opacity-40">Reject</button>
              </div>
            </div>
          )}
          <ul className="flex flex-wrap gap-x-4 gap-y-2 border-b border-slate-200 p-4">
            {Object.entries(AGENTS).map(([key, name]) =>
              <li key={key} className="flex items-center gap-1">{name} <Badge status={agentStatus(key)} /></li>)}
          </ul>
          <ol className="divide-y divide-slate-100 px-4">
            {timeline.map(e => (
              <li key={e.event_id} className="py-2">
                <div className="flex items-center gap-2">
                  <span className="font-medium">{AGENTS[e.agent_name]}</span>
                  <span className="text-xs text-slate-500">{e.event_type.replaceAll('_', ' ')}</span>
                  <span className="ml-auto text-xs text-slate-400">{new Date(e.timestamp).toLocaleTimeString()}</span>
                  <Badge status={rowStatus(e)} />
                </div>
                <p className="text-slate-600">{e.message}</p>
                {e.tool_name && (
                  <details className="mt-1">
                    <summary className="cursor-pointer text-teal-700">{e.tool_name}
                      {e.duration_ms !== undefined && ` (${e.duration_ms} ms)`}</summary>
                    <pre className="mt-1 overflow-x-auto rounded bg-slate-50 p-2 text-xs">
                      {JSON.stringify({ input: e.input, output: e.output }, null, 2)}</pre>
                  </details>
                )}
              </li>
            ))}
          </ol>
        </div>
      )}
    </section>
  )
}
