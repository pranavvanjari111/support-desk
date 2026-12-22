import { useEffect, useState } from 'react'
import Chat from './components/chat/Chat'
import Monitor from './components/monitor/Monitor'
import { Customer, getCustomers } from './services/api'

export default function App() {
  const [customers, setCustomers] = useState<Customer[]>([])
  const [error, setError] = useState('')
  const [selected, setSelected] = useState('')
  const customerId = selected || customers[0]?.id
  const [context, setContext] = useState({ conversationId: '', executionId: '' })

  useEffect(() => {
    getCustomers().then(setCustomers)
      .catch(() => setError('Can’t reach the backend. Start it, then reload.'))
  }, [])

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-sm text-slate-800 lg:h-screen">
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-2">
        <h1 className="font-semibold">Support Desk</h1>
        <select aria-label="Demo customer" onChange={e => setSelected(e.target.value)} className="rounded border border-slate-300 px-2 py-1">
          {customers.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
      </header>
      {error && <p role="alert" className="bg-red-50 px-4 py-2 text-red-700">{error}</p>}
      <main className="grid min-h-0 flex-1 lg:grid-cols-[45fr_55fr]">
        {customerId ? <Chat key={`chat-${customerId}`} customerId={customerId}
          onContext={(conversationId, executionId) => setContext({ conversationId, executionId })} /> : <section />}
        <Monitor key={`monitor-${customerId}`} {...context} />
      </main>
    </div>
  )
}
