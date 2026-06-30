import { Download } from 'lucide-react'
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, PieChart, Pie, Cell } from 'recharts'
import { useUsageStats } from '../hooks/useApi'
import { formatNumber, formatDate } from '../lib/utils'

const COLORS = ['#10b981', '#3b82f6', '#f59e0b', '#ef4444']

export default function Usage() {
  const { data, loading } = useUsageStats()

  function exportCSV() {
    const rows = data?.daily?.map((d: { date: string; calls: number }) => `${d.date},${d.calls}`) || []
    const csv = `Date,API Calls\n${rows.join('\n')}`
    const blob = new Blob([csv], { type: 'text/csv' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url; a.download = 'freshlead-usage.csv'; a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Usage Analytics</h1>
          <p className="text-sm text-slate-500">Track your API consumption over time.</p>
        </div>
        <button
          onClick={exportCSV}
          className="flex items-center gap-2 px-4 py-2 bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 text-sm font-medium rounded-lg transition-colors"
        >
          <Download size={15} /> Export CSV
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-lg border border-slate-200 p-5">
          <h3 className="text-base font-semibold text-slate-900 mb-4">Monthly Usage</h3>
          <div className="h-64">
            {loading ? (
              <div className="h-full bg-slate-100 animate-pulse rounded" />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data?.monthly || []} margin={{ top: 5, right: 10, left: -20, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="month" tick={{ fontSize: 12, fill: '#94a3b8' }} />
                  <YAxis tick={{ fontSize: 12, fill: '#94a3b8' }} />
                  <Tooltip contentStyle={{ borderRadius: '8px', border: '1px solid #e2e8f0', fontSize: '13px' }} formatter={(value: number) => [`${formatNumber(value)} calls`, 'API Calls']} />
                  <Bar dataKey="calls" fill="#10b981" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="bg-white rounded-lg border border-slate-200 p-5">
          <h3 className="text-base font-semibold text-slate-900 mb-4">Endpoint Breakdown</h3>
          <div className="h-64">
            {loading ? (
              <div className="h-full bg-slate-100 animate-pulse rounded" />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={data?.endpoints || []}
                    cx="50%"
                    cy="50%"
                    innerRadius={60}
                    outerRadius={90}
                    dataKey="value"
                    nameKey="name"
                    label={(entry: { name: string; value: number }) => `${entry.name.split(' ')[1]?.slice(0, 10) || ''}: ${entry.value}`}
                  >
                    {(data?.endpoints || []).map((_: unknown, index: number) => (
                      <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>

      <div className="bg-white rounded-lg border border-slate-200 overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200">
          <h3 className="text-base font-semibold text-slate-900">Daily Usage Details</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 border-b border-slate-200">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-slate-500">Date</th>
                <th className="text-right px-4 py-3 font-medium text-slate-500">API Calls</th>
                <th className="text-right px-4 py-3 font-medium text-slate-500">% of Average</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(data?.daily || []).slice().reverse().map((day: { date: string; calls: number }) => {
                const avg = (data?.daily || []).reduce((s: number, d: { calls: number }) => s + d.calls, 0) / ((data?.daily?.length) || 1)
                const pct = ((day.calls / avg) * 100).toFixed(0)
                return (
                  <tr key={day.date} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5 text-slate-700">{formatDate(day.date)}</td>
                    <td className="px-4 py-2.5 text-right font-medium text-slate-900">{formatNumber(day.calls)}</td>
                    <td className="px-4 py-2.5 text-right">
                      <span className={`text-xs font-medium ${parseInt(pct) > 110 ? 'text-emerald-600' : parseInt(pct) < 90 ? 'text-amber-600' : 'text-slate-500'}`}>
                        {pct}%
                      </span>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
