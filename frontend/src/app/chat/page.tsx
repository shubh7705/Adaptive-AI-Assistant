'use client'

import { useChat } from './useChat'
import { ArrowUp, Check, Code2, Copy, Feather, Lightbulb, Orbit, Square, ImagePlus } from 'lucide-react'
import Answer from '@/components/Answer'
import ModelPicker from '@/components/ModelPicker'
const starters = [
  { label: 'Write something', icon: Feather, prompt: 'Help me write a first draft of ' },
  { label: 'Explore an idea', icon: Lightbulb, prompt: 'Help me brainstorm ideas for ' },
  { label: 'Work on code', icon: Code2, prompt: 'Help me understand this code:\n' },
]

export default function Chat() {
  const { messages, image, setImage, input, setInput, model, setModel, models, ready, busy, notice, setNotice, copied, setCopied, controller, field, scroll, followRef, canSend, send } = useChat()
  const empty = !messages.length
  return <div className={'chat-view ' + (empty ? 'is-empty' : 'has-turns')}>
    <header className="chat-heading"><span className="heading-dot"/>{empty ? 'New conversation' : messages[0].content}</header>
    {!empty && <div className="turn-scroll" ref={scroll} onScroll={e => { const el = e.currentTarget; followRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 100 }}>
      <div className="turns">{messages.map(m => m.role === 'user' ?
        <div className="user-turn" key={m.id}>{m.content}</div> :
        <article key={m.id} className="assistant-turn"><span className="answer-mark"><Orbit size={18}/></span>
          <div className="answer-body"><div className="answer-label">Adaptive Chat AI {m.model && <small>{m.model}</small>}</div>
            <Answer message={m}/>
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
          <textarea ref={field} aria-label="Message Adaptive Chat AI" placeholder="Message Adaptive Chat AI…" value={input}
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
