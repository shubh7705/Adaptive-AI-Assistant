'use client'

import { useEffect, useState } from 'react'
import { api } from '@/lib/api'
import type { Readiness as Status } from '@/lib/generated'

export default function Readiness({ details = false }) {
  const [status, setStatus] = useState<Status | null>()
  useEffect(() => {
    let active = true
    const refresh = () => api.ready().then(data => { if (active) setStatus(data) })
      .catch(() => { if (active) setStatus(null) })
    void refresh()
    const timer = setInterval(refresh, 30000)
    return () => { active = false; clearInterval(timer) }
  }, [])
  if (!status) return <p role="status">{status === null ? 'Gateway unreachable' : 'Checking gateway...'}</p>
  return <div role="status">
    <span className={status.ready ? 'text-emerald-400' : 'text-amber-400'}>{status.ready ? 'Gateway ready' : 'Gateway degraded'}</span>
    {details && <dl className="mt-4 divide-y divide-zinc-700">
      {([['Database', status.database], ['Redis', status.redis], ['Embeddings', status.embeddings],
         ['Provider key configured', status.provider]] as const).map(([name,ok]) =>
        <div key={name} className="flex justify-between py-3"><dt>{name}</dt><dd>{ok ? 'Yes' : 'No'}</dd></div>)}
      {status.memory_fallback && <div className="py-3 text-amber-400">In-memory fallback detected</div>}
    </dl>}
  </div>
}
