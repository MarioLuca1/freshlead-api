import ApiKeyManager from '../components/ApiKeyManager'

export default function ApiKeys() {
  return (
    <div>
      <div className="mb-6">
        <h1 className="text-xl font-bold text-slate-900">API Keys</h1>
        <p className="text-sm text-slate-500">Create and manage API keys for accessing the FreshLead API.</p>
      </div>
      <ApiKeyManager />
    </div>
  )
}
