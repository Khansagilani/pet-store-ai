import { useEffect, useRef, useState } from 'react'
import './App.css'

const backendUrl = import.meta.env.VITE_BACKEND_URL || 'http://127.0.0.1:8010'

function App() {
  const [file, setFile] = useState(null)
  const [documents, setDocuments] = useState([])
  const [stats, setStats] = useState(null)
  const [selectedDocument, setSelectedDocument] = useState(null)
  const [chunks, setChunks] = useState([])
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState('')
  const fileInputRef = useRef(null)

  async function refreshDashboard() {
    try {
      const [statsResponse, documentsResponse] = await Promise.all([
        fetch(`${backendUrl}/dashboard/stats`),
        fetch(`${backendUrl}/dashboard/documents`),
      ])
      if (!statsResponse.ok || !documentsResponse.ok) throw new Error('Unable to refresh dashboard data.')
      setStats(await statsResponse.json())
      setDocuments(await documentsResponse.json())
    } catch (requestError) {
      setError(requestError.message || 'Unable to reach the local backend.')
    }
  }

  async function selectDocument(document) {
    setSelectedDocument(document)
    try {
      const response = await fetch(`${backendUrl}/dashboard/documents/${document.id}/chunks`)
      if (!response.ok) throw new Error('Unable to load document chunks.')
      setChunks(await response.json())
    } catch (requestError) {
      setError(requestError.message || 'Unable to load chunks.')
    }
  }

  useEffect(() => {
    refreshDashboard()
    const poller = window.setInterval(refreshDashboard, 2000)
    return () => window.clearInterval(poller)
  }, [])

  useEffect(() => {
    if (selectedDocument) {
      const current = documents.find((document) => document.id === selectedDocument.id)
      if (current) selectDocument(current)
    }
  }, [documents])

  async function uploadPdf(event) {
    event.preventDefault()
    // Read the DOM input too: this remains reliable if a browser submits before React
    // has committed the file-change state update.
    const selectedFile = file || fileInputRef.current?.files?.[0]
    if (!selectedFile) {
      setError('Choose a PDF file first.')
      return
    }
    setUploading(true)
    setError('')
    const formData = new FormData()
    formData.append('file', selectedFile)
    try {
      const response = await fetch(`${backendUrl}/upload?asynchronous=true`, { method: 'POST', body: formData })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Upload failed.')
      setFile(null)
      if (fileInputRef.current) fileInputRef.current.value = ''
      await refreshDashboard()
      const newDocument = { id: data.document_id, source_file: data.source_file }
      setSelectedDocument(newDocument)
      setChunks([])
    } catch (requestError) {
      setError(requestError.message || 'Unable to upload the document.')
    } finally {
      setUploading(false)
    }
  }

  return (
    <main className="dashboard-shell">
      <header className="dashboard-header">
        <div>
          <p className="eyebrow">LOCAL-ONLY DEVELOPER DASHBOARD</p>
          <h1>Knowledge base control room</h1>
          <p>Monitor PDF ingestion, chunk quality, and retrieval readiness.</p>
        </div>
        <div className="local-badge">Local backend: <code>{backendUrl}</code></div>
      </header>

      <section className="stats-grid" aria-label="Knowledge base statistics">
        <Stat label="Documents" value={stats?.total_documents ?? '—'} />
        <Stat label="Chunks" value={stats?.total_chunks ?? '—'} />
        <Stat label="Average score" value={stats ? Number(stats.average_chunk_score).toFixed(2) : '—'} />
        <Stat label="Failed chunks" value={stats?.failed_chunk_count ?? '—'} danger={stats?.failed_chunk_count > 0} />
      </section>

      <section className="upload-panel" aria-labelledby="upload-heading">
        <div>
          <p className="section-kicker">INGESTION</p>
          <h2 id="upload-heading">Upload a PDF</h2>
          <p>The dashboard polls status every two seconds while chunks are embedded and indexed.</p>
        </div>
        <form onSubmit={uploadPdf}>
          <input ref={fileInputRef} type="file" accept="application/pdf,.pdf" onChange={(event) => setFile(event.currentTarget.files?.[0] || null)} />
          <button type="submit" disabled={uploading}>{uploading ? 'Queueing upload…' : 'Upload and process'}</button>
        </form>
      </section>
      {error && <p className="notice error" role="alert">{error}</p>}

      <section className="workspace-grid">
        <section className="documents-panel" aria-labelledby="documents-heading">
          <div className="section-heading"><div><p className="section-kicker">INGESTION RUNS</p><h2 id="documents-heading">Documents</h2></div><span>{documents.length} total</span></div>
          <div className="document-list">
            {documents.map((document) => (
              <button className={`document-row ${selectedDocument?.id === document.id ? 'selected' : ''}`} key={document.id} onClick={() => selectDocument(document)}>
                <span className="document-main"><strong>{document.source_file}</strong><small>{document.page_count} pages · {document.chunk_count} chunks</small></span>
                <span className={`status ${document.status}`}>{document.status}</span>
                <span className="progress-track"><span style={{ width: `${document.progress_percent}%` }} /></span>
                <small>{document.upserted_chunk_count} indexed · {document.failed_chunk_count} failed</small>
              </button>
            ))}
            {!documents.length && <p className="empty-state">No PDFs ingested yet.</p>}
          </div>
        </section>

        <section className="chunks-panel" aria-labelledby="chunks-heading">
          <div className="section-heading"><div><p className="section-kicker">CHUNK INSPECTOR</p><h2 id="chunks-heading">{selectedDocument?.source_file || 'Select a document'}</h2></div>{selectedDocument && <span>{chunks.length} chunks</span>}</div>
          <div className="chunk-list">
            {chunks.map((chunk) => <article className="chunk-card" key={chunk.id}><div><span>Page {chunk.page_number} · Chunk {chunk.chunk_index + 1}</span><span className={`status ${chunk.ingestion_status}`}>{chunk.ingestion_status}</span></div><p>{chunk.chunk_text}</p><footer><span>{chunk.char_count} characters</span><span>Score: {chunk.score == null ? '—' : Number(chunk.score).toFixed(2)}</span></footer></article>)}
            {selectedDocument && !chunks.length && <p className="empty-state">Waiting for chunk data…</p>}
          </div>
        </section>
      </section>
    </main>
  )
}

function Stat({ label, value, danger }) {
  return <article className={`stat-card ${danger ? 'danger' : ''}`}><span>{label}</span><strong>{value}</strong></article>
}

export default App
