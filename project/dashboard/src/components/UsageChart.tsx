import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts'
import type { UsageDay } from '../lib/mockData'

interface UsageChartProps {
  data: UsageDay[]
  loading?: boolean
}

export default function UsageChart({ data, loading }: UsageChartProps) {
  if (loading) {
    return (
      <div className="bg-white rounded-lg border border-slate-200 p-5 animate-pulse">
        <div className="h-5 bg-slate-200 rounded w-32 mb-4" />
        <div className="h-64 bg-slate-100 rounded" />
      </div>
    )
  }
  return (
    <div className="bg-white rounded-lg border border-slate-200 p-5">
      <h3 className="text-base font-semibold text-slate-900 mb-4">API Calls (30 Days)</h3>
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 5, right: 10, left: -20, bottom: 5 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis dataKey="date" tick={{ fontSize: 12, fill: '#94a3b8' }} tickFormatter={(v: string) => v.slice(5)} />
            <YAxis tick={{ fontSize: 12, fill: '#94a3b8' }} />
            <Tooltip
              contentStyle={{ borderRadius: '8px', border: '1px solid #e2e8f0', fontSize: '13px' }}
              formatter={(value: number) => [`${value} calls`, 'API Calls']}
            />
            <Line type="monotone" dataKey="calls" stroke="#10b981" strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}
