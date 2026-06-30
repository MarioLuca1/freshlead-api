import { useState } from 'react'
import { CreditCard, Check } from 'lucide-react'
import SubscriptionCard from '../components/SubscriptionCard'
import { useSubscription } from '../hooks/useApi'
import { subscriptionPlans, currentPlan } from '../lib/mockData'
import { formatDate, formatNumber } from '../lib/utils'

export default function Subscription() {
  const { data, loading } = useSubscription()
  const [selectedPlan, setSelectedPlan] = useState(currentPlan.id)
  const plan = data?.plan || currentPlan
  const usage = data?.usage || 5432
  const history = data?.history || []
  const percentUsed = Math.min(100, Math.round((usage / plan.monthly_api_limit) * 100))

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900">Subscription</h1>
        <p className="text-sm text-slate-500">Manage your plan and billing.</p>
      </div>

      <div className="bg-white rounded-lg border border-slate-200 p-5">
        <div className="flex items-start justify-between mb-4">
          <div>
            <p className="text-sm text-slate-500">Current Plan</p>
            <p className="text-2xl font-bold text-slate-900">{plan.name}</p>
            <p className="text-sm text-slate-500 mt-1">${plan.price}/month — Renews July 1, 2026</p>
          </div>
          <div className="p-3 bg-emerald-50 rounded-lg">
            <CreditCard size={24} className="text-emerald-600" />
          </div>
        </div>
        <div className="mb-2">
          <div className="flex items-center justify-between text-sm mb-1">
            <span className="text-slate-600">API Usage</span>
            <span className="font-medium text-slate-900">{formatNumber(usage)} / {formatNumber(plan.monthly_api_limit)} calls ({percentUsed}%)</span>
          </div>
          <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
            <div className="h-full bg-emerald-500 rounded-full transition-all" style={{ width: `${percentUsed}%` }} />
          </div>
        </div>
        {percentUsed > 80 && (
          <p className="text-xs text-amber-600 mt-2">You're approaching your monthly limit. Consider upgrading.</p>
        )}
      </div>

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-80 bg-white rounded-lg border border-slate-200 animate-pulse" />
          ))}
        </div>
      ) : (
        <SubscriptionCard plans={subscriptionPlans} currentPlanId={selectedPlan} onSelect={setSelectedPlan} />
      )}

      <div className="bg-white rounded-lg border border-slate-200 overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200">
          <h3 className="text-base font-semibold text-slate-900">Billing History</h3>
        </div>
        <table className="w-full text-sm">
          <thead className="bg-slate-50 border-b border-slate-200">
            <tr>
              <th className="text-left px-4 py-3 font-medium text-slate-500">Description</th>
              <th className="text-left px-4 py-3 font-medium text-slate-500">Date</th>
              <th className="text-right px-4 py-3 font-medium text-slate-500">Amount</th>
              <th className="text-left px-4 py-3 font-medium text-slate-500">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {history.map((inv: { id: string; description: string; date: string; amount: number; status: string }) => (
              <tr key={inv.id} className="hover:bg-slate-50">
                <td className="px-4 py-3 font-medium text-slate-900">{inv.description}</td>
                <td className="px-4 py-3 text-slate-500">{formatDate(inv.date)}</td>
                <td className="px-4 py-3 text-right font-medium text-slate-900">${inv.amount}</td>
                <td className="px-4 py-3">
                  <span className="inline-flex items-center gap-1 text-emerald-600 text-xs font-medium">
                    <Check size={12} /> {inv.status}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
