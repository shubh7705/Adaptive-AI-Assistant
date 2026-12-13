'use client'

import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowUp, Check, Code2, Copy, Feather, Lightbulb, Orbit, Square, ImagePlus } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import ModelPicker, { type RegistryModel } from '@/components/ModelPicker'
import { readChat, saveChat, type Message } from '@/lib/chat-history'

const api = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'
const starters = [
  { label: 'Write something', icon: Feather, prompt: 'Help me write a first draft of ' },
  { label: 'Explore an idea', icon: Lightbulb, prompt: 'Help me brainstorm ideas for ' },
  { label: 'Work on code', icon: Code2, prompt: 'Help me understand this code:\n' },
]

export default function Chat() {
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
  const follow = useRef(true)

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
          fetch(api + '/api/v1/registry/', { signal: abort.signal }),
          fetch(api + '/api/v1/registry/personal', { credentials: 'include', cache: 'no-store', signal: abort.signal })
        ])
        if (!system.ok || !personal.ok) throw new Error()
        const list: RegistryModel[] = [...(await personal.json()).map((m: RegistryModel) => ({ ...m, personal: true })), ...await system.json()]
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
    if (follow.current && scroll.current) scroll.current.scrollTop = scroll.current.scrollHeight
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
    follow.current = true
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
      const part = JSON.parse(data)
      if (part.model) answer.model = part.model
      if (part.token) answer.content += part.token
      if (part.error) answer.content += '\n\n' + part.error
      render(true)
    }
    try {
      const token = localStorage.getItem('auth_token')
      const res = await fetch(api + '/api/v1/chat/stream', {
        method: 'POST', credentials: 'include', signal: abort.signal,
        headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: 'Bearer ' + token } : {}) },
        body: JSON.stringify({ query, ...(image ? { image } : {}), session_id: chatId, ...(model ? { manual_model_id: model } : {}) })
      })
      if (!res.ok || !res.body) {
        const detail = await res.json().catch(() => null)
        throw new Error(typeof detail?.detail === 'string' ? detail.detail : 'Could not get a response.')
      }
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

  const empty = !messages.length
  return <div className={'chat-view ' + (empty ? 'is-empty' : 'has-turns')}>
    <header className="chat-heading"><span className="heading-dot"/>{empty ? 'New conversation' : messages[0].content}</header>
    {!empty && <div className="turn-scroll" ref={scroll} onScroll={e => { const el = e.currentTarget; follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 100 }}>
      <div className="turns">{messages.map(m => m.role === 'user' ?
        <div className="user-turn" key={m.id}>{m.content}</div> :
        <article key={m.id} className="assistant-turn"><span className="answer-mark"><Orbit size={18}/></span>
          <div className="answer-body"><div className="answer-label">Adaptive {m.model && <small>{m.model}</small>}</div>
            <div className="markdown"><ReactMarkdown>{m.content}</ReactMarkdown>{m.isStreaming && <span className="cursor"/>}</div>
            {!m.isStreaming && <button className="copy-answer" aria-label="Copy reply" title="Copy reply" onClick={async () => {
              try { await navigator.clipboard.writeText(m.content); setCopied(m.id) } catch { setNotice('Copy is unavailable in this browser.') }
            }}>{copied === m.id ? <Check size={14}/> : <Copy size={14}/>}</button>}
          </div></article>)}</div>
    </div>}
    <div className="composer-region">
      {empty && <div className="welcome"><div className="welcome-art" aria-hidden="true"><Orbit size={47} strokeWidth={1.35}/></div>
        <h1>How can I help<span> today?</span></h1></div>}
      <div className="composer-wrap">
        {notice && <p className="chat-notice" role="status">{notice}</p>}
        <form className="composer" onSubmit={send}>
          <textarea ref={field} aria-label="Message Adaptive" placeholder="Message Adaptive…" value={input}
            rows={Math.min(5, Math.max(2, input.split('\n').length))} onChange={e => setInput(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault(); e.currentTarget.form?.requestSubmit()
            } }}/>
          <div className="composer-bar">{image ? <button type="button" onClick={() => setImage('')}>Remove image</button> :
            <label style={{cursor:'pointer'}} title="Attach image"><ImagePlus size={20}/>
              <input aria-label="Attach image" type="file" accept="image/png,image/jpeg" disabled={busy}
                style={{width:1, opacity:0}} onChange={e => {
                  const file = e.target.files?.[0]
                  e.target.value = ''
                  if (!file) return
                  if (file.size > 5000000 || !['image/png','image/jpeg'].includes(file.type)) {
                    setNotice('Choose a PNG or JPEG up to 5 MB.'); return
                  }
                  const reader = new FileReader()
                  reader.onload = () => { setImage(String(reader.result)); setNotice('') }
                  reader.onerror = () => setNotice('Unable to read image.')
                  reader.readAsDataURL(file)
                }}/>
            </label>}
            <ModelPicker models={models} value={model} disabled={busy || !ready} onChange={id => { setModel(id); setNotice('') }}/>
            {busy ? <button type="button" className="send" aria-label="Stop response" onClick={() => controller.current?.abort()}><Square size={15} fill="currentColor"/></button> :
              <button type="submit" className="send" aria-label="Send message" disabled={!canSend}><ArrowUp size={20}/></button>}
          </div>
        </form>
        {empty && <div className="starters">{starters.map(({ label, icon: Icon, prompt }) => <button type="button" key={label}
          onClick={() => { setInput(prompt); field.current?.focus() }}><Icon size={15}/>{label}</button>)}</div>}
      </div>
    </div>
  </div>
}
