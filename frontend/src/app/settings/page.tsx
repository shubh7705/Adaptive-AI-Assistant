import Link from 'next/link'
import Readiness from '@/components/Readiness'

export default function Settings() {
  return <div className="space-y-6">
    <h1 className="text-2xl font-semibold">Settings</h1>
    <section className="panel p-6 space-y-3">
      <h2 className="text-lg font-medium">Personal models</h2>
      <p className="text-zinc-400">Saved keys are encrypted and linked to this browser. Clearing cookies will remove your access.</p>
      <Link className="text-violet-300 underline" href="/models">Manage models and keys</Link>
    </section>
    <section className="panel p-6 space-y-3">
      <h2 className="text-lg font-medium">Gateway status</h2>
      <Readiness details />
    </section>
  </div>
}
