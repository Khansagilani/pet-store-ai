import { useState } from 'react'
import './App.css'

const backendUrl = import.meta.env.VITE_BACKEND_URL || 'http://127.0.0.1:8010'

function App() {
  const [file, setFile] = useState(null)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [uploading, setUploading] = useState(false)

  async function uploadPdf(event) {
    event.preventDefault()
    if (!file) {
      setError('Choose a PDF file first.')
      return
    }

    setUploading(true)
    setError('')
    setResult(null)
    const formData = new FormData()
    formData.append('file', file)

    try {
      const response = await fetch(`${backendUrl}/upload`, { method: 'POST', body: formData })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Upload failed.')
      setResult(data)
    } catch (requestError) {
      setError(requestError.message || 'Unable to reach the backend.')
    } finally {
      setUploading(false)
    }
  }

  return (
    <main className="page-shell">
      <section className="hero-panel">
        <p className="eyebrow">LOCAL DEVELOPER DASHBOARD</p>
        <h1>Ingest pet-care knowledge.</h1>
        <p className="intro">Upload a PDF to extract and store its chunks in the local knowledge base.</p>
        <p className="connection">Backend: <code>{backendUrl}</code></p>
      </section>

      <section className="upload-panel" aria-labelledby="upload-heading">
        <h2 id="upload-heading">Upload a PDF</h2>
        <form onSubmit={uploadPdf}>
          <label className="file-field">
            <span>Select document</span>
            <input type="file" accept="application/pdf,.pdf" onChange={(event) => setFile(event.target.files?.[0] || null)} />
          </label>
          {file && <p className="selected-file">Selected: {file.name}</p>}
          <button type="submit" disabled={uploading}>{uploading ? 'Extracting…' : 'Upload and chunk PDF'}</button>
        </form>
        {error && <p className="notice error" role="alert">{error}</p>}
        {result && (
          <div className="notice success">
            <strong>Ingestion complete</strong>
            <dl>
              <div><dt>File</dt><dd>{result.source_file}</dd></div>
              <div><dt>Pages</dt><dd>{result.page_count}</dd></div>
              <div><dt>Chunks</dt><dd>{result.chunk_count}</dd></div>
              <div><dt>Strategy</dt><dd>{result.chunking.strategy}</dd></div>
            </dl>
          </div>
        )}
      </section>
    </main>
  )
}

export default App
