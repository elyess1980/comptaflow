import { useState, useEffect } from 'react'
import { apiRequest, API_BASE } from './api'
import {
  Upload,
  FileText,
  CheckCircle,
  XCircle,
  Clock,
  Plus,
  Download,
  ShieldCheck,
  AlertTriangle,
  File,
  ChevronRight,
} from 'lucide-react'

function App() {
  const [apiStatus, setApiStatus] = useState('checking')
  const [apiKey, setApiKey] = useState(localStorage.getItem('compta_api_key') || '')
  const [uploadResult, setUploadResult] = useState(null)
  const [lotId, setLotId] = useState('')
  const [lotData, setLotData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)

  useEffect(() => {
    checkHealth()
  }, [])

  async function checkHealth() {
    try {
      const res = await fetch(`${API_BASE}/health`)
      const data = await res.json()
      setApiStatus(data.status === 'ok' ? 'ok' : 'error')
      setError(null)
    } catch (err) {
      setApiStatus('error')
      setError("API inaccessible. Lancez : `uv run python -m api.__main__`")
    }
  }

  async function handleUpload(e) {
    e.preventDefault()
    if (!apiKey) { setError('Saisissez une clé API'); return }
    const file = e.target.elements.file.files[0]
    if (!file) { setError('Choisissez un fichier'); return }

    const formData = new FormData()
    formData.append('files', file)
    formData.append('client_id', e.target.elements.client_id.value || 'demo-client')

    const idempotencyKey = 'compta-' + Date.now()

    setLoading(true)
    setError(null)
    setMessage(null)

    try {
      const res = await fetch(`${API_BASE}/pieces/upload`, {
        method: 'POST',
        headers: {
          'X-API-Key': apiKey,
          'Idempotency-Key': idempotencyKey,
        },
        body: formData,
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Erreur upload')
      setUploadResult(data)
      setMessage('Pièce uploadée avec succès !')
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  async function fetchLot() {
    if (!lotId) { setError('Saisissez un ID de lot'); return }
    if (!apiKey) { setError('Saisissez une clé API'); return }

    setLoading(true)
    setError(null)

    try {
      const res = await fetch(`${API_BASE}/lots/${lotId}`, {
        headers: { 'X-API-Key': apiKey },
      })
      if (res.status === 404) throw new Error('Lot non trouvé')
      if (!res.ok) throw new Error('Erreur lors de la récupération')
      const data = await res.json()
      setLotData(data)
    } catch (err) {
      setError(err.message)
      setLotData(null)
    } finally {
      setLoading(false)
    }
  }

  async function approveLot() {
    if (!lotId || !apiKey) return
    setLoading(true)
    setError(null)
    try {
      const res = await fetch(`${API_BASE}/lots/${lotId}/approve`, {
        method: 'POST',
        headers: {
          'X-API-Key': apiKey,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ approved: true }),
      })
      if (!res.ok) throw new Error('Erreur approbation')
      const data = await res.json()
      setMessage('Lot approuvé !')
      setLotData(prev => prev ? { ...prev, status: 'approved' } : prev)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  async function exportLot() {
    if (!lotId || !apiKey) return
    setLoading(true)
    setError(null)
    try {
      const res = await fetch(`${API_BASE}/lots/${lot_id}/export`, {
        method: 'POST',
        headers: { 'X-API-Key': apiKey },
      })
      if (!res.ok) throw new Error('Erreur export')
      const blob = await res.blob()
      const url = window.URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `lot_${lotId}.csv`
      document.body.appendChild(a)
      a.click()
      window.URL.revokeObjectURL(url)
      document.body.removeChild(a)
      setMessage('Export CSV téléchargé')
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const statusColor = apiStatus === 'ok' ? 'text-green-600 bg-green-100' : 'text-red-600 bg-red-100'

  return (
    <div className="min-h-screen bg-gray-50 py-8 px-4 sm:px-6 lg:px-8">
      <div className="max-w-7xl mx-auto mb-8">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
              <Upload className="w-5 h-5 text-blue-600" /> ComptaFlow
            </h1>
            <p className="text-gray-600 text-sm">Pré-comptabilité multi-agents — Interface web</p>
          </div>
          <div className={`flex items-center gap-2 px-3 py-1 rounded-md text-sm font-medium ${statusColor}`}>
            <span className={`w-2 h-2 rounded-full ${apiStatus === 'ok' ? 'bg-green-500' : 'bg-red-500'}`}></span>
            {apiStatus === 'ok' ? 'API en ligne' : 'API hors ligne'}
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto mb-6">
        <div className="bg-white p-4 rounded-lg shadow-sm border border-gray-200">
          <label className="block text-sm font-medium text-gray-700 mb-2">Clé API</label>
          <input
            type="password"
            className="w-full md:w-96 px-3 py-2 border border-gray-300 rounded-md focus:ring-2 focus:ring-blue-500 outline-none"
            placeholder="X-API-Key"
            value={apiKey}
            onChange={(e) => {
              setApiKey(e.target.value)
              localStorage.setItem('compta_api_key', e.target.value)
            }}
          />
          <p className="text-xs text-gray-500 mt-1">Obtenue lors de l'initialisation de la base de données</p>
        </div>
      </div>

      {error && (
        <div className="max-w-7xl mx-auto mb-4">
          <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-md flex items-center gap-2">
            <AlertTriangle className="w-5 h-5" />
            <span>{error}</span>
          </div>
        </div>
      )}
      {message && (
        <div className="max-w-7xl mx-auto mb-4">
          <div className="bg-green-50 border border-green-200 text-green-700 px-4 py-3 rounded-md flex items-center gap-2">
            <CheckCircle className="w-5 h-5" />
            <span>{message}</span>
          </div>
        </div>
      )}

      <div className="max-w-7xl mx-auto grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Upload */}
        <div className="lg:col-span-2">
          <div className="bg-white p-6 rounded-lg shadow-sm border border-gray-200">
            <h2 className="text-lg font-semibold text-gray-900 mb-4 flex items-center gap-2">
              <Plus className="w-5 h-5 text-blue-600" /> Upload de pièce
            </h2>
            <form onSubmit={handleUpload} className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Fichier (CSV, PDF, TXT)</label>
                  <input
                    type="file"
                    name="file"
                    className="block w-full text-sm text-gray-500 file:mr-4 file:py-2 file:px-4 file:rounded-full file:border-0 file:text-sm file:font-semibold file:bg-blue-50 file:text-blue-700 hover:file:bg-blue-100 cursor-pointer"
                    accept=".csv,.pdf,.txt"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">ID Client</label>
                  <input
                    name="client_id"
                    type="text"
                    defaultValue="demo-client"
                    className="w-full px-3 py-2 border border-gray-300 rounded-md focus:ring-2 focus:ring-blue-500 outline-none"
                  />
                </div>
              </div>
              <button
                type="submit"
                disabled={loading || !apiKey || apiStatus !== 'ok'}
                className="w-full py-3 px-4 bg-blue-600 hover:bg-blue-700 disabled:bg-gray-300 disabled:cursor-not-allowed text-white font-semibold rounded-md transition-colors flex items-center justify-center gap-2"
              >
                {loading ? <Clock className="w-4 h-4 animate-spin" /> : <File className="w-4 h-4" />}
                {loading ? 'Envoi...' : 'Envoyer la pièce'}
              </button>
            </form>

            {uploadResult && (
              <div className="mt-6 p-4 bg-blue-50 border border-blue-200 rounded-md">
                <h3 className="text-sm font-semibold text-blue-900 mb-2">Résultat de l'upload</h3>
                <pre className="text-xs text-blue-800 bg-white p-3 rounded overflow-x-auto">{JSON.stringify(uploadResult, null, 2)}</pre>
              </div>
            )}
          </div>
        </div>

        {/* Lots */}
        <div className="lg:col-span-1">
          <div className="bg-white p-6 rounded-lg shadow-sm border border-gray-200 h-full">
            <h2 className="text-lg font-semibold text-gray-900 mb-4 flex items-center gap-2">
              <FileText className="w-5 h-5 text-indigo-600" /> Gérer un lot
            </h2>

            <div className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">ID du lot</label>
                <input
                  type="text"
                  placeholder="ex: LOT-123"
                  value={lotId}
                  onChange={(e) => setLotId(e.target.value)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-md focus:ring-2 focus:ring-indigo-500 outline-none"
                />
              </div>

              <button
                onClick={fetchLot}
                disabled={loading || !apiKey || apiStatus !== 'ok'}
                className="w-full py-2 px-4 bg-indigo-600 hover:bg-indigo-700 disabled:bg-gray-300 disabled:cursor-not-allowed text-white text-sm font-semibold rounded-md"
              >
                {loading ? 'Chargement...' : 'Voir le lot'}
              </button>

              {lotData && (
                <div className="mt-4 p-4 bg-indigo-50 border border-indigo-200 rounded-md">
                  <h3 className="text-sm font-semibold text-indigo-900 mb-2">Détails du lot</h3>
                  <div className="text-xs text-indigo-800 space-y-1">
                    <div className="flex justify-between">
                      <span className="font-medium">Statut :</span>
                      <span className={lotData.status === 'approved' ? 'text-green-600' : 'text-yellow-600'}>{lotData.status}</span>
                    </div>
                    <div className="flex justify-between"><span className="font-medium">ID :</span> <span>{lotData.id || lotId}</span></div>
                    <div className="flex justify-between"><span className="font-medium">Créé le :</span> <span>{lotData.created_at || 'N/A'}</span></div>
                    <div className="flex justify-between"><span className="font-medium">Pièces :</span> <span>{lotData.pieces_count || 'N/A'}</span></div>
                  </div>
                </div>
              )}

              {lotData && lotData.status !== 'approved' && (
                <button
                  onClick={approveLot}
                  disabled={loading}
                  className="w-full py-2 px-4 bg-green-600 hover:bg-green-700 disabled:bg-gray-300 disabled:cursor-not-allowed text-white text-sm font-semibold rounded-md"
                >
                  {loading ? 'Approbation...' : 'Approuver ce lot'}
                </button>
              )}

              {lotData && (
                <button
                  onClick={exportLot}
                  disabled={loading}
                  className="w-full py-2 px-4 bg-gray-600 hover:bg-gray-700 disabled:bg-gray-300 disabled:cursor-not-allowed text-white text-sm font-semibold rounded-md mt-2"
                >
                  {loading ? 'Export...' : 'Exporter CSV'}
                </button>
              )}
            </div>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto mt-12 pt-6 border-t border-gray-200">
        <p className="text-xs text-gray-500 text-center">
          ComptaFlow — Interface de démonstration. API backend FastAPI sur {API_BASE}
        </p>
      </div>
    </div>
  )
}

export default App
