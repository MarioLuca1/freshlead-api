import axios, { type AxiosInstance } from 'axios'
import { mockBusinesses, mockApiKeys, dailyUsage, monthlyUsage, endpointBreakdown, subscriptionPlans, billingHistory, recentActivity } from './mockData'

const USE_MOCK = true

const api: AxiosInstance = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1',
  headers: { 'Content-Type': 'application/json' },
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

api.interceptors.response.use(
  (res) => res,
  async (err) => {
    if (err.response?.status === 401) {
      localStorage.removeItem('access_token')
      window.location.hash = '#/login'
    }
    return Promise.reject(err)
  }
)

function delay(ms = 300) {
  return new Promise<void>((resolve) => setTimeout(resolve, ms))
}

export async function loginUser(email: string, password: string) {
  if (USE_MOCK) {
    await delay()
    if (email === 'demo@freshlead.dev' && password === 'demo123') {
      return { access_token: 'mock_jwt_token', token_type: 'bearer' }
    }
    throw new Error('Invalid credentials. Use demo@freshlead.dev / demo123')
  }
  const res = await api.post('/auth/login', { email, password })
  return res.data
}

export async function getBusinesses(params?: Record<string, string>) {
  if (USE_MOCK) {
    await delay()
    let filtered = [...mockBusinesses]
    if (params?.state) filtered = filtered.filter((b) => b.state === params.state)
    if (params?.city) filtered = filtered.filter((b) => b.city.toLowerCase().includes(params.city!.toLowerCase()))
    if (params?.industry) filtered = filtered.filter((b) => b.industry === params.industry)
    const page = parseInt(params?.page || '1')
    const limit = parseInt(params?.limit || '10')
    const start = (page - 1) * limit
    return {
      items: filtered.slice(start, start + limit),
      total: filtered.length,
      page,
      pages: Math.ceil(filtered.length / limit),
    }
  }
  const res = await api.get('/businesses', { params })
  return res.data
}

export async function getApiKeys() {
  if (USE_MOCK) { await delay(); return mockApiKeys }
  const res = await api.get('/keys')
  return res.data
}

export async function createApiKey(name: string) {
  if (USE_MOCK) {
    await delay()
    const newKey = {
      id: Date.now().toString(),
      name,
      prefix: `fl_${Math.random().toString(36).slice(2, 6)}****`,
      created_at: new Date().toISOString(),
      is_active: true,
      full_key: `fl_${Math.random().toString(36).slice(2)}${Math.random().toString(36).slice(2)}`,
    }
    return newKey
  }
  const res = await api.post('/keys', { name })
  return res.data
}

export async function revokeApiKey(id: string) {
  if (USE_MOCK) { await delay(); return { success: true } }
  const res = await api.delete(`/keys/${id}`)
  return res.data
}

export async function getUsageStats() {
  if (USE_MOCK) {
    await delay()
    return {
      daily: dailyUsage,
      monthly: monthlyUsage,
      endpoints: endpointBreakdown,
      total_calls_this_month: 5432,
      calls_remaining: subscriptionPlans[2].monthly_api_limit - 5432,
      active_keys: mockApiKeys.filter((k) => k.is_active).length,
      current_plan: 'Pro',
    }
  }
  const res = await api.get('/admin/usage')
  return res.data
}

export async function getSubscription() {
  if (USE_MOCK) {
    await delay()
    return {
      plan: subscriptionPlans[2],
      usage: 5432,
      history: billingHistory,
    }
  }
  const res = await api.get('/billing/subscription')
  return res.data
}

export async function getRecentActivity() {
  if (USE_MOCK) { await delay(); return recentActivity }
  const res = await api.get('/admin/usage/recent')
  return res.data
}

export default api
