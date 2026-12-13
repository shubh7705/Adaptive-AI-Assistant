'use client'

import { useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { Check, ChevronDown, Layers3, Plus } from 'lucide-react'

export interface RegistryModel {
  id: string
  name: string
  provider: string
  personal?: boolean
}

export default function ModelPicker({ models, value, onChange, disabled }: {
  models: RegistryModel[]; value: string; onChange: (id: string) => void; disabled: boolean
}) {
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (!open) return
    const outside = (e: PointerEvent) => { if (!root.current?.contains(e.target as Node)) setOpen(false) }
    const escape = (e: KeyboardEvent) => { if (e.key === 'Escape') { setOpen(false); trigger.current?.focus() } }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    return () => { document.removeEventListener('pointerdown', outside); document.removeEventListener('keydown', escape) }
  }, [open])
  const choose = (id: string) => { onChange(id); setOpen(false); trigger.current?.focus() }
  const current = models.find(m => m.id === value)
  return <div ref={root} className="picker" onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false) }}>
    <button type="button" className="picker-trigger" ref={trigger} disabled={disabled} aria-label="Choose model" aria-expanded={open} onClick={() => setOpen(!open)}>
      <Layers3 size={15}/><span>{value ? current?.name || 'Choose model' : 'Auto-select'}</span><ChevronDown size={14}/>
    </button>
    {open && <div className="picker-menu" role="group" aria-label="Available models">
      <button type="button" aria-pressed={!value} onClick={() => choose('')}><span>Auto-select<small>Route each message automatically</small></span>{!value && <Check size={15}/>}</button>
      {['My models', 'System models'].map(group => {
        const rows = models.filter(m => !!m.personal === (group === 'My models'))
        return rows.length > 0 && <section key={group}><h3>{group}</h3>{rows.map(m =>
          <button type="button" aria-pressed={m.id === value} key={m.id} onClick={() => choose(m.id)}><span>{m.name}<small>{m.provider}</small></span>{m.id === value && <Check size={15}/>}</button>)}</section>
      })}
      <Link href="/models"><Plus size={15}/> Manage models</Link>
    </div>}
  </div>
}
