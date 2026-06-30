import { Check } from 'lucide-react'
import type { SubscriptionPlan } from '../lib/mockData'

interface Props {
  plans: SubscriptionPlan[]
  currentPlanId: string
  onSelect: (planId: string) => void
}

export default function SubscriptionCard({ plans, currentPlanId, onSelect }: Props) {
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
      {plans.map((plan) => {
        const isCurrent = plan.id === currentPlanId
        return (
          <div
            key={plan.id}
            className={`rounded-lg border p-5 flex flex-col ${
              isCurrent ? 'border-emerald-500 bg-emerald-50/50 ring-1 ring-emerald-500' : 'border-slate-200 bg-white'
            }`}
          >
            <div className="mb-4">
              <h3 className="text-base font-semibold text-slate-900">{plan.name}</h3>
              <div className="flex items-baseline gap-1 mt-1">
                <span className="text-2xl font-bold text-slate-900">${plan.price}</span>
                <span className="text-sm text-slate-500">/mo</span>
              </div>
            </div>
            <ul className="space-y-2 mb-6 flex-1">
              {plan.features.map((f, i) => (
                <li key={i} className="flex items-start gap-2 text-sm text-slate-600">
                  <Check size={15} className="text-emerald-500 shrink-0 mt-0.5" />
                  <span>{f}</span>
                </li>
              ))}
            </ul>
            <button
              onClick={() => onSelect(plan.id)}
              className={`w-full py-2 rounded-lg text-sm font-medium transition-colors ${
                isCurrent
                  ? 'bg-slate-200 text-slate-500 cursor-default'
                  : 'bg-slate-900 hover:bg-slate-800 text-white'
              }`}
              disabled={isCurrent}
            >
              {isCurrent ? 'Current Plan' : plan.price > (plans.find(p => p.id === currentPlanId)?.price || 0) ? 'Upgrade' : 'Downgrade'}
            </button>
          </div>
        )
      })}
    </div>
  )
}
