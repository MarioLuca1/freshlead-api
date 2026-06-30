import { Zap, Key, CreditCard, TrendingUp, ArrowRight } from 'lucide-react'
import StatCard from '../components/StatCard'
import UsageChart from '../components/UsageChart'
import BusinessDataTable from '../components/BusinessDataTable'
import { useUsageStats, useBusinesses, useRecentActivity } from '../hooks/useApi'
import { formatNumber, formatDate } from '../lib/utils'

export default function Dashboard() {
  const { data: stats, loading: statsLoading } = useUsageStats()
  const { data: businesses } = useBusinesses({ limit: '10' })
  const { data: activity, loading: activityLoading } = useRecentActivity()

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900">Dashboard</h1>
        <p className="text-sm text-slate-500">Welcome back, John. Here's your API overview.</p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="API Calls (This Month)"
          value={formatNumber(stats?.total_calls_this_month || 5432)}
          subtitle="of 5,000 limit"
          icon={Zap}
          trend="+12% from last month"
          loading={statsLoading}
        />
        <StatCard
          title="Calls Remaining"
          value={formatNumber(stats?.calls_remaining || (5000 - 5432))}
          subtitle="Resets July 1st"
          icon={TrendingUp}
          loading={statsLoading}
        />
        <StatCard
          title="Active API Keys"
          value={stats?.active_keys || 3}
          subtitle="2 inactive keys"
          icon={Key}
          loading={statsLoading}
        />
        <StatCard
          title="Current Plan"
          value="Pro"
          subtitle="$199/month"
          icon={CreditCard}
          loading={statsLoading}
        />
      </div>

      <UsageChart data={stats?.daily || []} loading={statsLoading} />

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <div className="xl:col-span-2">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-base font-semibold text-slate-900">Recent Business Data</h2>
            <a href="#/api-keys" className="flex items-center gap-1 text-sm text-emerald-600 hover:text-emerald-700 font-medium">
              View all <ArrowRight size={14} />
            </a>
          </div>
          <BusinessDataTable
            businesses={businesses?.items || []}
            total={businesses?.total || 0}
          />
        </div>
        <div>
          <h2 className="text-base font-semibold text-slate-900 mb-3">Recent Activity</h2>
          <div className="bg-white rounded-lg border border-slate-200 divide-y divide-slate-100">
            {(activityLoading ? Array.from<undefined>({ length: 5 }) : (activity || []).slice(0, 8)).map((item: {id?: string; endpoint?: string; status?: number; timestamp?: string} | undefined, i: number) => (
              <div key={item?.id || i} className="px-4 py-3 flex items-center gap-3">
                <div className={`w-2 h-2 rounded-full shrink-0 ${
                  !item ? 'bg-slate-200' :
                  item.status === 200 ? 'bg-emerald-400' :
                  item.status === 429 ? 'bg-amber-400' : 'bg-red-400'
                }`} />
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-slate-700 truncate">
                    {item?.endpoint || 'GET /api/v1/businesses'}
                  </p>
                  <p className="text-xs text-slate-400">
                    {item?.timestamp ? formatDate(item.timestamp) : 'Loading...'}
                  </p>
                </div>
                <span className={`text-xs font-medium ${
                  !item ? 'text-slate-300' :
                  item.status === 200 ? 'text-emerald-600' :
                  item.status === 429 ? 'text-amber-600' : 'text-red-600'
                }`}>
                  {item?.status || '...'}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
