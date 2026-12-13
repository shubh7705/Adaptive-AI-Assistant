'use client'

import { Database, CheckCircle2, XCircle, Loader2 } from 'lucide-react'
import { useState, useEffect } from 'react'

import PersonalModels from '@/components/PersonalModels'

interface Model {
  id: string
  name: string
  provider: string
  cost_per_1k_tokens: number
  supports_tools: boolean
  supports_vision: boolean
  is_active: boolean
}

export default function ModelsRegistry() {
  const [models, setModels] = useState<Model[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [fetchError, setFetchError] = useState<string | null>(null)

  const fetchModels = () => {
    const apiUrl = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'
    fetch(`${apiUrl}/api/v1/registry/`)
      .then(res => res.json())
      .then(data => {
        setModels(Array.isArray(data) ? data : [])
        setIsLoading(false)
      })
      .catch(err => {
        console.error("Failed to fetch models:", err)
        setModels([])
        setFetchError("Failed to load models. Please check your connection.")
        setIsLoading(false)
      })
  }

  useEffect(() => {
    fetchModels()
  }, [])

  if (isLoading) {
    return (
      <div className="flex h-full w-full items-center justify-center min-h-[300px]">
        <Loader2 className="w-6 h-6 text-blue-500 animate-spin" />
      </div>
    )
  }

  if (fetchError) {
    return (
      <div className="flex h-full w-full items-center justify-center min-h-[300px]">
        <div className="text-center panel p-6 max-w-md">
          <p className="text-red-400 text-sm mb-3">{fetchError}</p>
          <button
            onClick={() => window.location.reload()}
            className="px-3 py-1.5 rounded-md bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium transition-colors"
          >
            Retry
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-6 pb-8">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-zinc-800 pb-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-100">
            Model Registry
          </h1>
          <p className="text-sm text-zinc-400 mt-1">
            Active LLMs, provider configurations, and routing capabilities.
          </p>
        </div>

      </div>

      <PersonalModels />
      <h2 className="font-semibold">System models</h2>
      <div className="panel overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left text-zinc-300">
            <thead className="text-[11px] uppercase tracking-wider bg-zinc-900 border-b border-zinc-800 text-zinc-400 font-medium">
              <tr>
                <th scope="col" className="px-5 py-3">Model Name</th>
                <th scope="col" className="px-5 py-3">Provider</th>
                <th scope="col" className="px-5 py-3">Cost / 1k Tokens</th>
                <th scope="col" className="px-5 py-3 text-center">Tools</th>
                <th scope="col" className="px-5 py-3 text-center">Vision</th>
                <th scope="col" className="px-5 py-3">Status</th>

              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-800/80">
              {models.map((model) => (
                <tr
                  key={model.name}
                  className="hover:bg-zinc-900/50 transition-colors"
                >
                  <td className="px-5 py-3 font-medium text-zinc-100 flex items-center gap-2.5">
                    <div className="p-1 bg-zinc-800 rounded text-zinc-400">
                      <Database className="h-3.5 w-3.5" />
                    </div>
                    <span>{model.name}</span>
                  </td>
                  <td className="px-5 py-3 capitalize text-zinc-300">{model.provider}</td>
                  <td className="px-5 py-3 text-zinc-300">${model.cost_per_1k_tokens.toFixed(4)}</td>
                  <td className="px-5 py-3 text-center">
                    {model.supports_tools ? (
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 mx-auto" />
                    ) : (
                      <XCircle className="h-3.5 w-3.5 text-zinc-600 mx-auto" />
                    )}
                  </td>
                  <td className="px-5 py-3 text-center">
                    {model.supports_vision ? (
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 mx-auto" />
                    ) : (
                      <XCircle className="h-3.5 w-3.5 text-zinc-600 mx-auto" />
                    )}
                  </td>
                  <td className="px-5 py-3">
                    <span className={`px-2 py-0.5 text-[11px] font-medium rounded border ${
                      model.is_active
                        ? 'bg-emerald-950/40 border-emerald-800/50 text-emerald-400'
                        : 'bg-zinc-900 border-zinc-800 text-zinc-500'
                    }`}>
                      {model.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </td>

                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

    </div>
  )
}
