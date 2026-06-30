import { useState } from 'react'
import { Copy, Check } from 'lucide-react'

const sections = [
  {
    id: 'auth',
    title: 'Authentication',
    content: `All API endpoints require authentication using an API key passed in the X-API-Key header.

Get your API key from the Dashboard > API Keys page. Include it in every request:

X-API-Key: fl_your_api_key_here

Rate limits are enforced per API key based on your subscription plan. Check the X-RateLimit-* headers in every response.`
  },
  {
    id: 'endpoints',
    title: 'Endpoints',
    content: '',
    endpoints: [
      {
        method: 'GET',
        path: '/api/v1/businesses',
        description: 'List all businesses with pagination and filters',
        params: 'page, limit, state, city, industry, entity_type, registration_date_from, registration_date_to, naics_code, sort_by, sort_order',
        response: '{ "items": [...], "total": 1000, "page": 1, "pages": 100 }'
      },
      {
        method: 'GET',
        path: '/api/v1/businesses/{id}',
        description: 'Get a single business by ID',
        params: 'id (path parameter)',
        response: '{ "id": "...", "business_name": "...", ... }'
      },
      {
        method: 'GET',
        path: '/api/v1/businesses/search',
        description: 'Full-text search across business names, descriptions, cities, and industries',
        params: 'q (search query), page, limit',
        response: '{ "items": [...], "total": 50, "page": 1, "pages": 5 }'
      },
      {
        method: 'GET',
        path: '/api/v1/businesses/stats',
        description: 'Aggregate statistics: counts by state, industry, and monthly trends',
        params: 'none',
        response: '{ "by_state": [...], "by_industry": [...], "monthly_trend": [...] }'
      },
    ]
  },
  {
    id: 'examples',
    title: 'Code Examples',
    content: '',
    examples: [
      {
        lang: 'cURL',
        code: `curl -X GET "https://api.freshlead.dev/api/v1/businesses?state=CA&limit=10" \\\
  -H "X-API-Key: fl_your_api_key"`},
      {
        lang: 'Python',
        code: `import requests

headers = {"X-API-Key": "fl_your_api_key"}
params = {"state": "CA", "limit": 10}

response = requests.get(
    "https://api.freshlead.dev/api/v1/businesses",
    headers=headers,
    params=params
)
data = response.json()
for business in data["items"]:
    print(business["business_name"], business["city"])`},
      {
        lang: 'JavaScript',
        code: `const headers = { "X-API-Key": "fl_your_api_key" };
const params = new URLSearchParams({ state: "CA", limit: "10" });

const response = await fetch(
  \`https://api.freshlead.dev/api/v1/businesses?\${params}\`,
  { headers }
);
const data = await response.json();
console.log(data.items.map(b => b.business_name));`},
    ]
  },
  {
    id: 'limits',
    title: 'Rate Limiting',
    content: `Rate limits are enforced using a token bucket algorithm. Each API key has its own limit based on the subscription plan:

Plan          | Rate Limit    | Monthly Quota
--------------|---------------|----------------
Free          | 10 req/min    | 100 calls
Starter ($49) | 60 req/min    | 1,000 calls
Pro ($199)    | 120 req/min   | 5,000 calls
Enterprise    | 300 req/min   | 20,000 calls

Response Headers:
- X-RateLimit-Limit: Maximum requests per minute
- X-RateLimit-Remaining: Requests remaining in current window
- X-RateLimit-Reset: Unix timestamp when the limit resets

If you exceed your rate limit, you'll receive a 429 Too Many Requests response. If you exceed your monthly quota, you'll receive a 403 Forbidden with quota_exceeded error code.`
  },
]

function CodeBlock({ code }: { code: string }) {
  const [copied, setCopied] = useState(false)
  function copy() {
    navigator.clipboard.writeText(code)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }
  return (
    <div className="relative group">
      <button onClick={copy} className="absolute top-2 right-2 p-1.5 bg-slate-700 hover:bg-slate-600 text-slate-300 rounded opacity-0 group-hover:opacity-100 transition-opacity">
        {copied ? <Check size={14} /> : <Copy size={14} />}
      </button>
      <pre className="bg-slate-900 text-slate-200 p-4 rounded-lg text-xs overflow-x-auto leading-relaxed"><code>{code}</code></pre>
    </div>
  )
}

export default function Documentation() {
  const [active, setActive] = useState('auth')

  return (
    <div className="max-w-4xl">
      <div className="mb-6">
        <h1 className="text-xl font-bold text-slate-900">API Documentation</h1>
        <p className="text-sm text-slate-500">Integrate FreshLead API into your application.</p>
      </div>

      <div className="flex gap-6">
        <nav className="w-48 shrink-0 hidden lg:block">
          <div className="sticky top-4 space-y-1">
            {sections.map((s) => (
              <button
                key={s.id}
                onClick={() => setActive(s.id)}
                className={`w-full text-left px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                  active === s.id ? 'bg-emerald-50 text-emerald-700' : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                {s.title}
              </button>
            ))}
          </div>
        </nav>

        <div className="flex-1 min-w-0">
          {sections.map((section) => (
            <div key={section.id} id={section.id} className={active === section.id ? '' : 'hidden lg:hidden'}>
              <div className="lg:hidden mb-4">
                <select
                  value={active}
                  onChange={(e) => setActive(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-200 rounded-lg text-sm"
                >
                  {sections.map((s) => <option key={s.id} value={s.id}>{s.title}</option>)}
                </select>
              </div>
              <h2 className="text-lg font-bold text-slate-900 mb-4">{section.title}</h2>

              {section.content && (
                <div className="prose prose-sm max-w-none text-slate-600 whitespace-pre-line mb-6 leading-relaxed">
                  {section.content}
                </div>
              )}

              {section.endpoints && (
                <div className="space-y-4 mb-6">
                  {section.endpoints.map((ep, i) => (
                    <div key={i} className="bg-white rounded-lg border border-slate-200 p-4">
                      <div className="flex items-center gap-2 mb-2">
                        <span className="px-2 py-0.5 text-xs font-bold bg-blue-100 text-blue-700 rounded">{ep.method}</span>
                        <code className="text-sm font-mono text-slate-900">{ep.path}</code>
                      </div>
                      <p className="text-sm text-slate-600 mb-2">{ep.description}</p>
                      <p className="text-xs text-slate-500 mb-1"><strong>Params:</strong> {ep.params}</p>
                      <CodeBlock code={ep.response} />
                    </div>
                  ))}
                </div>
              )}

              {section.examples && (
                <div className="space-y-4 mb-6">
                  {section.examples.map((ex, i) => (
                    <div key={i}>
                      <p className="text-sm font-medium text-slate-700 mb-2">{ex.lang}</p>
                      <CodeBlock code={ex.code} />
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
