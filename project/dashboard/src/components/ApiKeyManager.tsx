import { useState } from 'react'
import { Key, Copy, Trash2, Plus, X } from 'lucide-react'
import { mockApiKeys } from '../lib/mockData'
import { formatDate } from '../lib/utils'

interface ApiKeyFull {
  id: string; name: string; prefix: string; created_at: string;
  last_used_at?: string; is_active: boolean; full_key?: string;
}

export default function ApiKeyManager() {
  const [keys, setKeys] = useState<ApiKeyFull[]>(mockApiKeys as ApiKeyFull[])
  const [showCreate, setShowCreate] = useState(false)
  const [newKeyName, setNewKeyName] = useState('')
  const [justCreated, setJustCreated] = useState<ApiKeyFull | null>(null)

  function handleCreate() {
    if (!newKeyName.trim()) return
    const fullKey = `fl_${Array.from({ length: 48 }, () => Math.random().toString(36)[2]).join('')}`
    const key: ApiKeyFull = {
      id: Date.now().toString(),
      name: newKeyName,
      prefix: `fl_${fullKey.slice(3, 7)}****`,
      created_at: new Date().toISOString(),
      is_active: true,
      full_key: fullKey,
    }
    setKeys([key, ...keys])
    setJustCreated(key)
    setNewKeyName('')
    setShowCreate(false)
  }

  function handleRevoke(id: string) {
    if (!confirm('Revoke this API key? This action cannot be undone.')) return
    setKeys(keys.map((k) => k.id === id ? { ...k, is_active: false } : k))
  }

  function copyToClipboard(text: string) {
    navigator.clipboard.writeText(text)
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg font-semibold text-slate-900">API Keys</h2>
        <button
          onClick={() => setShowCreate(true)}
          className="flex items-center gap-2 px-4 py-2 bg-emerald-500 hover:bg-emerald-600 text-white text-sm font-medium rounded-lg transition-colors"
        >
          <Plus size={16} /> Create Key
        </button>
      </div>

      {justCreated && (
        <div className="mb-4 p-4 bg-emerald-50 border border-emerald-200 rounded-lg">
          <div className="flex items-center justify-between mb-2">
            <p className="text-sm font-medium text-emerald-800">API Key Created — Copy it now, it won't be shown again!</p>
            <button onClick={() => setJustCreated(null)} className="text-emerald-600 hover:text-emerald-800"><X size={16} /></button>
          </div>
          <div className="flex items-center gap-2">
            <code className="flex-1 bg-white px-3 py-2 rounded border border-emerald-200 text-xs font-mono break-all">{justCreated.full_key}</code>
            <button onClick={() => copyToClipboard(justCreated.full_key!)} className="p-2 bg-emerald-500 hover:bg-emerald-600 text-white rounded-lg">
              <Copy size={14} />
            </button>
          </div>
        </div>
      )}

      {showCreate && (
        <div className="mb-4 p-4 bg-white border border-slate-200 rounded-lg">
          <div className="flex items-center gap-3">
            <input
              type="text"
              value={newKeyName}
              onChange={(e) => setNewKeyName(e.target.value)}
              placeholder="Key name (e.g., Production API)"
              className="flex-1 px-3 py-2 border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/30 focus:border-emerald-500"
              onKeyDown={(e) => e.key === 'Enter' && handleCreate()}
            />
            <button onClick={handleCreate} className="px-4 py-2 bg-emerald-500 hover:bg-emerald-600 text-white text-sm font-medium rounded-lg">Create</button>
            <button onClick={() => setShowCreate(false)} className="px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-600 text-sm rounded-lg">Cancel</button>
          </div>
        </div>
      )}

      <div className="bg-white rounded-lg border border-slate-200 overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 border-b border-slate-200">
            <tr>
              <th className="text-left px-4 py-3 font-medium text-slate-500">Name</th>
              <th className="text-left px-4 py-3 font-medium text-slate-500">Key</th>
              <th className="text-left px-4 py-3 font-medium text-slate-500">Created</th>
              <th className="text-left px-4 py-3 font-medium text-slate-500">Last Used</th>
              <th className="text-left px-4 py-3 font-medium text-slate-500">Status</th>
              <th className="text-right px-4 py-3 font-medium text-slate-500">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {keys.map((key) => (
              <tr key={key.id} className="hover:bg-slate-50">
                <td className="px-4 py-3 font-medium text-slate-900">{key.name}</td>
                <td className="px-4 py-3">
                  <div className="flex items-center gap-1.5">
                    <Key size={14} className="text-slate-400" />
                    <span className="font-mono text-slate-600">{key.prefix}</span>
                  </div>
                </td>
                <td className="px-4 py-3 text-slate-500">{formatDate(key.created_at)}</td>
                <td className="px-4 py-3 text-slate-500">{key.last_used_at ? formatDate(key.last_used_at) : 'Never'}</td>
                <td className="px-4 py-3">
                  <span className={`inline-flex px-2 py-0.5 text-xs font-medium rounded-full ${key.is_active ? 'bg-emerald-100 text-emerald-700' : 'bg-slate-100 text-slate-500'}`}>
                    {key.is_active ? 'Active' : 'Revoked'}
                  </span>
                </td>
                <td className="px-4 py-3 text-right">
                  {key.is_active && (
                    <button onClick={() => handleRevoke(key.id)} className="p-1.5 text-slate-400 hover:text-red-600 hover:bg-red-50 rounded-lg transition-colors" title="Revoke key">
                      <Trash2 size={15} />
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
