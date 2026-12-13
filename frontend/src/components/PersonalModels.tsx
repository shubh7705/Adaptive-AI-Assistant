'use client'

import Link from 'next/link'
import { FormEvent, useEffect, useState } from 'react'

const base = (process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000') + '/api/v1/registry/personal'
type SavedModel = { id: string; name: string; provider: string; status: string; checked_at: string }

async function loadModels(): Promise<SavedModel[]> {
  const response = await fetch(base, { credentials: 'include', cache: 'no-store' })
  if (!response.ok) throw new Error('Could not load your saved models.')
  return response.json()
}

export default function PersonalModels() {
  const [models, setModels] = useState<SavedModel[]>([])
  const [loading, setLoading] = useState(true)
  const [form, setForm] = useState<'add' | SavedModel | null>(null)
  const [name, setName] = useState('')
  const [provider, setProvider] = useState('openrouter')
  const [key, setKey] = useState('')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    let active = true
    loadModels().then(rows => { if (active) setModels(rows) })
      .catch(() => { if (active) setError('Could not load your saved models.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])

  function open(target: 'add' | SavedModel | null) {
    setKey('')
    setName('')
    setError('')
    setNotice('')
    setForm(target)
  }

  async function action(id: string, url: string, method: string, message: string, body?: object) {
    setBusy(id)
    setError('')
    setNotice('')
    try {
      const response = await fetch(base + url, {
        method, credentials: 'include', headers: { 'Content-Type': 'application/json' },
        body: body ? JSON.stringify(body) : undefined
      })
      if (!response.ok) {
        const result = await response.json().catch(() => ({}))
        throw new Error(typeof result.detail === 'string' ? result.detail : 'The request failed.')
      }
      setNotice(message)
      setForm(null)
      setKey('')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Request failed.')
    } finally {
      try { setModels(await loadModels()) } catch { setError('Could not refresh your model list.') }
      setBusy('')
    }
  }

  function save(event: FormEvent) {
    event.preventDefault()
    if (form === 'add') {
      void action('save', '', 'POST', 'Model saved. Select Use in Chat to start.', { name, provider, api_key: key })
    } else if (form) {
      void action('save', '/' + form.id, 'PATCH', 'API key updated.', { api_key: key })
    }
  }

  const button = 'rounded border border-zinc-700 px-3 py-1.5 text-xs hover:bg-zinc-800 disabled:opacity-50'
  return <section className="panel p-5 space-y-4">
    <div className="flex items-center justify-between gap-2">
      <div><h2 className="font-semibold text-zinc-100">My models</h2>
        <p className="text-xs text-zinc-400 mt-1">Saved for this browser. Select a model to use your key in chat.</p></div>
      <button className={button} disabled={!!busy} onClick={() => open('add')}>Add model</button>
    </div>
    {form && <form className="space-y-3 max-w-md border-y border-zinc-800 py-4" onSubmit={save}>
      {form === 'add' ? <>
        <label className="block text-sm">Provider<select className="panel-input w-full p-2" value={provider} onChange={e => setProvider(e.target.value)}>
          <option value="openrouter">OpenRouter</option><option value="google">Google Gemini</option><option value="groq">Groq</option>
        </select></label>
        <label className="block text-sm">Model ID<input className="panel-input w-full p-2" required maxLength={200} value={name}
          placeholder="Exact ID from the provider" onChange={e => setName(e.target.value)} /></label>
      </> : <h3>Replace key for {form.name}</h3>}
      <label className="block text-sm">API key<input required maxLength={8192} type="password" autoComplete="off" spellCheck={false}
        className="panel-input w-full p-2" value={key} onChange={e => setKey(e.target.value)} /></label>
      <p className="text-xs text-zinc-400">Checking availability sends a short request to your provider and may incur a charge.</p>
      <div className="flex gap-2"><button className={button} disabled={!!busy}>{busy === 'save' ? 'Checking…' : 'Check availability and save'}</button>
        <button type="button" className={button} disabled={!!busy} onClick={() => open(null)}>Cancel</button></div>
    </form>}
    {error && <p role="alert" className="text-sm text-red-400">{error}</p>}
    {notice && <p role="status" className="text-sm text-emerald-400">{notice}</p>}
    {loading && <p className="text-sm text-zinc-400">Loading saved models…</p>}
    {models.map(model => <div key={model.id} className="border-t border-zinc-800 pt-3 flex flex-wrap items-center justify-between gap-3">
      <div><h3 className="font-medium text-sm">{model.name}</h3>
        <p className="text-xs text-zinc-400">{model.provider} · {model.status} · Checked {new Date(model.checked_at).toLocaleString()}</p></div>
      <div className="flex flex-wrap gap-2">
        <Link className="rounded bg-blue-600 px-3 py-1.5 text-xs text-white" href={'/chat?model=' + encodeURIComponent(model.id)}>Use in Chat</Link>
        <button className={button} disabled={!!busy} title="Sends a short provider request" onClick={() => void action(model.id, '/' + model.id + '/check', 'POST', 'Model responded successfully.')}>{busy === model.id ? 'Working…' : 'Check availability'}</button>
        <button className={button} disabled={!!busy} onClick={() => open(model)}>Replace key</button>
        <button className={button} disabled={!!busy} onClick={() => { if (window.confirm('Remove this saved model and its API key?')) void action(model.id, '/' + model.id, 'DELETE', 'Model removed.') }}>Remove</button>
      </div>
    </div>)}
  </section>
}
