import { useEffect, useRef, useState, type FormEvent } from 'react'
import type { RegistryModel } from '@/components/ModelPicker'
import { readChat, saveChat, type Message } from '@/lib/chat-history'
import { api, type StreamEvent } from '@/lib/api'

export function useChat() {
  const [messages, setMessages] = useState<Message[]>([])
  const [image, setImage] = useState('')
  const [input, setInput] = useState('')
  const [model, setModel] = useState('')
  const [models, setModels] = useState<RegistryModel[]>([])
  const [ready, setReady] = useState(false)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [copied, setCopied] = useState('')
  const session = useRef('')
  const controller = useRef<AbortController | null>(null)
  const field = useRef<HTMLTextAreaElement>(null)
  const scroll = useRef<HTMLDivElement>(null)
  const followRef = useRef(true)

  useEffect(() => {
    const abort = new AbortController()
    async function load() {
      const params = new URLSearchParams(window.location.search)
      const saved = readChat(params.get('thread'))
      const selected = params.get('model') || saved?.model || ''
      await Promise.resolve()
      if (abort.signal.aborted) return
      session.current = saved?.id || crypto.randomUUID()
      setModel(selected)
      if (saved) setMessages(saved.messages)
      try {
        const [system, personal] = await Promise.all([
          api.models(abort.signal), api.personal(abort.signal)
        ])
        const list: RegistryModel[] = [...personal.map(m => ({ ...m, personal: true })), ...system]
        if (abort.signal.aborted) return
        setModels(list)
        if (selected && !list.some(m => m.id === selected)) setNotice('The saved model is unavailable. Choose another model below.')
      } catch {
        if (!abort.signal.aborted) setNotice('Could not load the model list. Refresh to retry.')
      } finally { if (!abort.signal.aborted) setReady(true) }
    }
    void load()
    return () => { abort.abort(); controller.current?.abort() }
  }, [])
  useEffect(() => {
    if (followRef.current && scroll.current) scroll.current.scrollTop = scroll.current.scrollHeight
  }, [messages])

  const canSend = ready && (!!input.trim() || !!image) && !busy && (!model || models.some(m => m.id === model))
  async function send(event: FormEvent) {
    event.preventDefault()
    if (!canSend || controller.current) return
    const abort = new AbortController()
    controller.current = abort
    const query = input.trim() || 'Describe the attached image.'
    setImage('')
    const chatId = session.current
    const turns: Message[] = [...messages, { id: crypto.randomUUID(), role: 'user', content: query }]
    const answer: Message = { id: crypto.randomUUID(), role: 'assistant', content: '' }
    const render = (streaming: boolean) => setMessages([...turns, { ...answer, isStreaming: streaming }])
    followRef.current = true
    saveChat(chatId, turns, model)
    window.history.replaceState(window.history.state, '', '/chat?thread=' + encodeURIComponent(chatId))
    setInput('')
    setBusy(true)
    render(true)
    function consume(event: string) {
      const line = event.split('\n').find(l => l.startsWith('data:'))
      if (!line) return
      const data = line.slice(5).trim()
      if (data === '[DONE]') return
      let part: StreamEvent
      try { part = JSON.parse(data) } catch { throw new Error('Invalid stream event.') }
      if (part.type === 'done') return
      if ('model' in part) answer.model = part.model
      if ('token' in part) answer.content += part.token
      if ('error' in part) answer.content += '\n\n' + part.error
      render(true)
    }
    try {
      const res = await api.stream({ query, ...(image ? { image } : {}),
        session_id: chatId, ...(model ? { manual_model_id: model } : {}) }, abort.signal)
      if (!res.body) throw new Error('Missing response stream.')
      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      while (true) {
        const { value, done } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const events = buffer.split('\n\n')
        buffer = events.pop() || ''
        events.forEach(consume)
      }
      consume(buffer + decoder.decode())
      if (!answer.content.trim()) answer.content = 'The model returned an empty reply.'
    } catch (error) {
      if (abort.signal.aborted) answer.content ||= 'Response stopped.'
      else answer.content += '\n\n' + (error instanceof Error ? error.message : 'Chat request failed.')
    } finally {
      saveChat(chatId, [...turns, answer], model)
      controller.current = null
      render(false)
      setBusy(false)
    }
  }

  return { messages, image, setImage, input, setInput, model, setModel, models, ready, busy, notice, setNotice, copied, setCopied, controller, field, scroll, followRef, canSend, send }
}
