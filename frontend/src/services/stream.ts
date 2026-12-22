export type Activity = {
  type: 'activity'; event_id: string; event_type: string; agent_name: string; message: string
  status: string; timestamp: string; tool_name?: string; call_id?: string
  input?: unknown; output?: unknown; duration_ms?: number; intent?: string; selected?: string
}
export type Run = { _id: string; user_message: string; status: string }

export function watch(executionId: string, onActivity: (e: Activity) => void, onDone: () => void) {
  const es = new EventSource(`/api/executions/${executionId}/stream`)
  es.onmessage = m => {
    const event = JSON.parse(m.data)
    if (event.type === 'activity') onActivity(event)
    if (event.type === 'done') { es.close(); onDone() }
  }
  return () => es.close()
}

export async function getRuns(conversationId: string): Promise<Run[]> {
  const res = await fetch(`/api/conversations/${conversationId}/executions`)
  return res.ok ? res.json() : []
}
