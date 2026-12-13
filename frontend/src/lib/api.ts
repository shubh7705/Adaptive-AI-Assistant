import type * as T from './generated'

const base = (process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000').replace(/\/$/, '') + '/api/v1'

async function request(path: string, init: RequestInit = {}) {
  const res = await fetch(base + path, { credentials: 'include', cache: 'no-store', ...init })
  if (!res.ok && !(path === '/ready' && res.status === 503)) {
    const result = await res.json().catch(() => null)
    throw new Error(typeof result?.detail === 'string' ? result.detail : 'Request failed.')
  }
  return res
}

async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  return (await request(path, { signal })).json()
}

const json = (method: string, body?: object) => ({
  method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
})

export type StreamEvent = T.Meta | T.Token | T.Fallback | T.Error | T.Done
export const api = {
  ready: () => get<T.Readiness>('/ready'),
  summary: () => get<T.DashboardSummary>('/analytics/summary'),
  distribution: () => get<T.RoutingDistribution>('/analytics/routing-distribution'),
  costs: () => get<T.ProviderCost[]>('/analytics/cost-by-provider'),
  samples: () => get<T.TimeSample[]>('/analytics/time-series'),
  models: (signal?: AbortSignal) => get<T.ModelRegistryResponse[]>('/registry', signal),
  personal: (signal?: AbortSignal) => get<T.ModelView[]>('/registry/personal', signal),
  change: (url: string, method: 'POST'|'PATCH'|'DELETE', body?: T.Registration | T.KeyInput) =>
    request('/registry/personal' + url, json(method, body)),
  stream: (body: T.ChatRequest, signal: AbortSignal) => request('/chat/stream', { ...json('POST',body), signal }),
}
