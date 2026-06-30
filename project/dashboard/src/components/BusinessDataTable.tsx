import { useState } from 'react'
import { ChevronLeft, ChevronRight, ArrowUpDown } from 'lucide-react'
import type { Business } from '../lib/mockData'
import { formatDate } from '../lib/utils'

interface Props {
  businesses: Business[]
  total: number
}

export default function BusinessDataTable({ businesses, total }: Props) {
  const [page, setPage] = useState(1)
  const [sortField, setSortField] = useState<keyof Business>('registration_date')
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc')

  const limit = 10
  const pages = Math.ceil(total / limit)

  function toggleSort(field: keyof Business) {
    if (sortField === field) {
      setSortDir(sortDir === 'asc' ? 'desc' : 'asc')
    } else {
      setSortField(field)
      setSortDir('asc')
    }
  }

  const sorted = [...businesses].sort((a, b) => {
    const av = a[sortField] || ''
    const bv = b[sortField] || ''
    if (av < bv) return sortDir === 'asc' ? -1 : 1
    if (av > bv) return sortDir === 'asc' ? 1 : -1
    return 0
  })

  const start = (page - 1) * limit
  const pageData = sorted.slice(start, start + limit)

  return (
    <div className="bg-white rounded-lg border border-slate-200 overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 border-b border-slate-200">
            <tr>
              {[
                { key: 'business_name' as const, label: 'Business Name' },
                { key: 'city' as const, label: 'City' },
                { key: 'state' as const, label: 'State' },
                { key: 'industry' as const, label: 'Industry' },
                { key: 'registration_date' as const, label: 'Reg. Date' },
                { key: 'entity_type' as const, label: 'Entity' },
              ].map((col) => (
                <th
                  key={col.key}
                  onClick={() => toggleSort(col.key)}
                  className="text-left px-4 py-3 font-medium text-slate-500 cursor-pointer select-none hover:text-slate-700 whitespace-nowrap"
                >
                  <div className="flex items-center gap-1">
                    {col.label}
                    <ArrowUpDown size={13} className={sortField === col.key ? 'text-emerald-500' : 'text-slate-300'} />
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {pageData.map((b) => (
              <tr key={b.id} className="hover:bg-slate-50">
                <td className="px-4 py-3 font-medium text-slate-900 max-w-[200px] truncate">{b.business_name}</td>
                <td className="px-4 py-3 text-slate-600">{b.city}</td>
                <td className="px-4 py-3">
                  <span className="inline-flex px-2 py-0.5 text-xs font-medium rounded bg-slate-100 text-slate-700">{b.state}</span>
                </td>
                <td className="px-4 py-3 text-slate-600">{b.industry}</td>
                <td className="px-4 py-3 text-slate-500 whitespace-nowrap">{formatDate(b.registration_date)}</td>
                <td className="px-4 py-3">
                  <span className={`inline-flex px-2 py-0.5 text-xs font-medium rounded-full ${
                    b.entity_type === 'LLC' ? 'bg-blue-100 text-blue-700' :
                    b.entity_type === 'Corporation' ? 'bg-purple-100 text-purple-700' :
                    'bg-orange-100 text-orange-700'
                  }`}>{b.entity_type}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex items-center justify-between px-4 py-3 border-t border-slate-200 bg-slate-50/50">
        <p className="text-xs text-slate-500">
          Showing {start + 1}-{Math.min(start + limit, total)} of {total}
        </p>
        <div className="flex items-center gap-1">
          <button onClick={() => setPage(Math.max(1, page - 1))} disabled={page <= 1} className="p-1.5 rounded hover:bg-slate-200 disabled:opacity-30 disabled:cursor-not-allowed">
            <ChevronLeft size={16} />
          </button>
          <span className="text-xs px-2 text-slate-600">Page {page} of {pages}</span>
          <button onClick={() => setPage(Math.min(pages, page + 1))} disabled={page >= pages} className="p-1.5 rounded hover:bg-slate-200 disabled:opacity-30 disabled:cursor-not-allowed">
            <ChevronRight size={16} />
          </button>
        </div>
      </div>
    </div>
  )
}
