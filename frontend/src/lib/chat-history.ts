export interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  isStreaming?: boolean
  model?: string
}

export interface SavedChat {
  id: string
  title: string
  messages: Message[]
  model: string
  updated: number
}

const prefix = 'adaptive.chat.v1.'

export function readChat(id: string | null): SavedChat | null {
  if (!id) return null
  try {
    const chat = JSON.parse(localStorage.getItem(prefix + id) || 'null')
    return chat?.id === id && Array.isArray(chat.messages) ? chat : null
  } catch { return null }
}

export function recentChats(): SavedChat[] {
  try {
    return Object.keys(localStorage).filter(key => key.startsWith(prefix))
      .map(key => readChat(key.slice(prefix.length))).filter((chat): chat is SavedChat => !!chat)
      .sort((a, b) => b.updated - a.updated)
  } catch { return [] }
}

export function saveChat(id: string, messages: Message[], model: string) {
  try {
    const title = messages.find(m => m.role === 'user')?.content.trim().slice(0, 72)
    if (!title) return
    localStorage.setItem(prefix + id, JSON.stringify({ id, title, messages, model, updated: Date.now() }))
    window.dispatchEvent(new Event('adaptive-history'))
  } catch { /* Chat remains usable when browser storage is full or disabled. */ }
}
