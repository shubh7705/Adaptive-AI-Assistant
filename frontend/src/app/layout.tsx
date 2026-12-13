import type { Metadata } from 'next'
import './globals.css'
import Sidebar from '@/components/Sidebar'

export const metadata: Metadata = { title: 'Adaptive Chat AI', description: 'Chat with your AI models in one workspace.' }

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en" className="dark"><body className="workspace"><Sidebar/><main className="workspace-main">{children}</main></body></html>
}
