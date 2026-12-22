export type Customer = { id: string; name: string; email: string }
export type Conversation = { _id: string; title: string }
export type Message = { _id: string; sender: 'customer' | 'assistant'; content: string; timestamp: string }

async function request<T>(url: string, body?: object): Promise<T> {
  const res = await fetch(`/api${url}`, body && {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  return res.json()
}

export const getCustomers = () => request<Customer[]>('/demo/customers')
export const getConversations = (id: string) => request<Conversation[]>(`/conversations?customer_id=${id}`)
export const getMessages = (id: string) => request<Message[]>(`/conversations/${id}/messages`)
export const createConversation = (customer_id: string) =>
  request<Conversation>('/conversations', { customer_id })
export const sendChat = (conversation_id: string, customer_id: string, message: string) =>
  request<{ execution_id: string }>('/chat', { conversation_id, customer_id, message })
