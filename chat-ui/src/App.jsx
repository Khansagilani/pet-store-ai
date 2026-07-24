import { useState } from 'react'
import './App.css'

const backendUrl = __BACKEND_URL__
const welcomeMessage = {
  role: 'assistant',
  text: 'Hi! I’m Paws & Whiskers. Ask me about everyday care for dogs, cats, rabbits, fish, and more.',
}

function App() {
  const [messages, setMessages] = useState([welcomeMessage])
  const [draft, setDraft] = useState('')
  const [sending, setSending] = useState(false)

  async function sendMessage(event) {
    event.preventDefault()
    const message = draft.trim()
    if (!message || sending) return

    setMessages((current) => [...current, { role: 'user', text: message }])
    setDraft('')
    setSending(true)
    try {
      const response = await fetch(`${backendUrl}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message,
          history: messages.map(({ role, text }) => ({ role, text })),
        }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'I could not answer that right now.')
      setMessages((current) => [...current, { role: 'assistant', text: data.answer }])
    } catch (error) {
      setMessages((current) => [...current, { role: 'assistant', error: true, text: error.message || 'Please try again in a moment.' }])
    } finally {
      setSending(false)
    }
  }

  return (
    <main className="chat-shell">
      <header className="chat-header">
        <div className="brand-mark">P</div>
        <div><strong>Paws & Whiskers</strong><span>Pet care, explained simply</span></div>
      </header>

      <section className="conversation" aria-label="Chat conversation" aria-live="polite">
        {messages.map((message, index) => <article className={`message ${message.role} ${message.error ? 'error' : ''}`} key={`${message.role}-${index}`}><p>{message.text}</p></article>)}
        {sending && <article className="message assistant typing" aria-label="Thinking"><span /><span /><span /></article>}
      </section>

      <form className="composer" onSubmit={sendMessage}>
        <label className="sr-only" htmlFor="message">Ask a pet-care question</label>
        <textarea id="message" value={draft} onChange={(event) => setDraft(event.target.value)} placeholder="Ask about your pet’s care…" rows="1" disabled={sending} onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); sendMessage(event) } }} />
        <button type="submit" disabled={sending || !draft.trim()}>{sending ? 'Thinking…' : 'Send'}</button>
      </form>
      <p className="care-note">For urgent concerns, please contact a veterinarian.</p>
    </main>
  )
}

export default App
