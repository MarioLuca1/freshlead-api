import { useState, useEffect } from 'react'
import { getBusinesses, getApiKeys, getUsageStats, getSubscription, getRecentActivity, createApiKey, revokeApiKey } from '../lib/api'

function useAsync<T>(fetcher: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<Error | null>(null)

  useEffect(() => {
    setLoading(true)
    fetcher()
      .then(setData)
      .catch(setError)
      .finally(() => setLoading(false))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)

  return { data, loading, error, refetch: () => fetcher().then(setData) }
}

export function useBusinesses(params?: Record<string, string>) {
  return useAsync(() => getBusinesses(params), [JSON.stringify(params)])
}

export function useApiKeys() {
  return useAsync(() => getApiKeys(), [])
}

export function useUsageStats() {
  return useAsync(() => getUsageStats(), [])
}

export function useSubscription() {
  return useAsync(() => getSubscription(), [])
}

export function useRecentActivity() {
  return useAsync(() => getRecentActivity(), [])
}

export { createApiKey, revokeApiKey }
