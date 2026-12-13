'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { useEffect, useState } from 'react'
import { Orbit, Layers3, SquarePen, ChartNoAxesCombined, Settings2, PanelsTopLeft, PanelLeftClose, Menu, MessageSquare } from 'lucide-react'
import { recentChats, type SavedChat } from '@/lib/chat-history'

const links = [
  { name: 'Models', href: '/models', icon: Layers3 },
  { name: 'Overview', href: '/overview', icon: PanelsTopLeft },
  { name: 'Analytics', href: '/analytics', icon: ChartNoAxesCombined },
  { name: 'Settings', href: '/settings', icon: Settings2 },
]

export default function Sidebar() {
  const pathname = usePathname()
  const [open, setOpen] = useState(false)
  const [chats, setChats] = useState<SavedChat[]>([])
  useEffect(() => {
    const update = () => setChats(recentChats())
    const timer = window.setTimeout(update, 0)
    window.addEventListener('adaptive-history', update)
    window.addEventListener('storage', update)
    return () => { clearTimeout(timer); window.removeEventListener('adaptive-history', update); window.removeEventListener('storage', update) }
  }, [])
  return <>
    <button className="mobile-menu" aria-expanded={open} aria-label="Open navigation" onClick={() => setOpen(true)}><Menu size={19}/></button>
    {open && <button className="nav-scrim" aria-label="Close navigation" onClick={() => setOpen(false)}/>}
    <aside className={'chat-nav' + (open ? ' nav-open' : '')}>
      <div className="brand-row"><Link href="/" className="brand"><Orbit size={25}/> Adaptive Chat AI</Link>
        <button className="mobile-close" aria-label="Close navigation" onClick={() => setOpen(false)}><PanelLeftClose size={18}/></button></div>
      <a className="new-chat" href="/chat"><SquarePen size={16}/> New chat</a>
      <nav aria-label="Workspace">{links.map(({name,href,icon: Icon}) =>
        <Link href={href} key={href} aria-current={pathname === href ? 'page' : undefined} onClick={() => setOpen(false)}><Icon size={16}/>{name}</Link>)}</nav>
      <section className="recent"><h2>Recent chats</h2>
        {chats.length ? chats.map(chat => <a key={chat.id} href={'/chat?thread=' + encodeURIComponent(chat.id)} title={chat.title}><MessageSquare size={14}/><span>{chat.title}</span></a>) :
          <p>Your conversations appear here.</p>}
      </section>
      <div className="nav-footer"><span className="workspace-icon"><Orbit size={18}/></span><span>Personal workspace<small>On this browser</small></span></div>
    </aside>
  </>
}
