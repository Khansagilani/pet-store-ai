import { useRef, useState } from 'react'
import './App.css'

const backendUrl = __BACKEND_URL__
const requestTimeoutMs = 35000
const supportedPets = [
  { name: 'Dogs', icon: '🐶', prompt: 'What should I know about dog daily care?' },
  { name: 'Cats', icon: '🐱', prompt: 'How can I keep my cat healthy and enriched?' },
  { name: 'Rabbits', icon: '🐰', prompt: 'What should I feed my rabbit?' },
  { name: 'Guinea pigs', icon: '🐹', prompt: 'What does a guinea pig need in its diet?' },
  { name: 'Hamsters', icon: '🐹', prompt: 'How do I create a good habitat for my hamster?' },
  { name: 'Parrots', icon: '🦜', prompt: 'How can I support my parrot’s wellbeing?' },
  { name: 'Freshwater fish', icon: '🐠', prompt: 'How do I care for a freshwater fish tank?' },
]

function App() {
  const [messages, setMessages] = useState([])
  const [draft, setDraft] = useState('')
  const [sending, setSending] = useState(false)
  const greeted = useRef(false)

  async function sendMessage(event) {
    event.preventDefault()
    const message = draft.trim()
    if (!message || sending) return

    setMessages((current) => [...current, { role: 'user', text: message }])
    setDraft('')
    const normalized = message.toLowerCase().replace(/[!?.,]+$/g, '').trim()
    const isGreeting = ['hi', 'hello', 'hey', 'good morning', 'good afternoon', 'good evening'].includes(normalized)
    if (isGreeting && greeted.current) return

    setSending(true)
    if (isGreeting) greeted.current = true
    const controller = new AbortController()
    const timeout = window.setTimeout(() => controller.abort(), requestTimeoutMs)
    try {
      const response = await fetch(`${backendUrl}/chat`, {
        method: 'POST',
        signal: controller.signal,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message,
          history: messages.map(({ role, text }) => ({ role, text })),
        }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'I could not answer that right now.')
      if (data.answer) setMessages((current) => [...current, { role: 'assistant', text: data.answer }])
    } catch (error) {
      const text = error.name === 'AbortError'
        ? 'The request took too long. Please try again.'
        : (error.message || 'Please try again in a moment.')
      setMessages((current) => [...current, { role: 'assistant', error: true, text }])
    } finally {
      window.clearTimeout(timeout)
      setSending(false)
    }
  }

  function choosePet(prompt) {
    setDraft(prompt)
    window.requestAnimationFrame(() => document.getElementById('message')?.focus())
  }

  return (
    <main className="chat-shell">
      <header className="chat-header">
        <div className="brand-mark">P</div>
        <div><strong>Paws &amp; Whiskers</strong><span>Pet care, explained simply</span></div>
      </header>

      <section className="conversation" aria-label="Chat conversation" aria-live="polite">
        {messages.length === 0 && !sending && <div className="welcome-panel">
          <div className="welcome-icon" aria-hidden="true">✦</div>
          <p className="eyebrow">Your pet-care companion</p>
          <h1>What can we help you care for?</h1>
          <p className="welcome-copy">Ask us a question about any of these pets. Choose one to get started, or type your own question below.</p>
          <div className="pet-grid">
            {supportedPets.map((pet) => <button className="pet-card" type="button" key={pet.name} onClick={() => choosePet(pet.prompt)}>
              <span className="pet-icon" aria-hidden="true">{pet.icon}</span>
              <span>{pet.name}</span>
            </button>)}
          </div>
        </div>}
        {messages.map((message, index) => <article className={`message ${message.role} ${message.error ? 'error' : ''}`} key={`${message.role}-${index}`}><p>{message.text}</p></article>)}
        {sending && <article className="message assistant typing" aria-label="Thinking"><span /><span /><span /></article>}
      </section>

      <form className="composer" onSubmit={sendMessage}>
        <label className="sr-only" htmlFor="message">Ask a pet-care question</label>
        <textarea id="message" value={draft} onChange={(event) => setDraft(event.target.value)} placeholder="Ask about your pet's care..." rows="1" disabled={sending} onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); sendMessage(event) } }} />
        <button type="submit" disabled={sending || !draft.trim()}>{sending ? 'Thinking...' : 'Send'}</button>
      </form>
      <p className="care-note">For urgent concerns, please contact a veterinarian.</p>
    </main>
  )
}

export default App
