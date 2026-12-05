import { useState } from 'react'
import { registerAccount } from '../api.js'

export default function Register({ onBack, onSuccess }) {
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const enabled = import.meta.env.VITE_REGISTRATION_ENABLED === 'true'

  async function submit(event) {
    event.preventDefault()
    if (!enabled || loading) return
    setError('')
    if (!fullName.trim() || !email.trim()) return setError('Enter your name and email.')
    if (password.length < 8) return setError('Use at least 8 characters for your password.')
    if (password !== confirmation) return setError('Passwords do not match.')
    setLoading(true)
    try {
      await registerAccount({ fullName, email, password })
      onSuccess(email.trim())
    } catch (err) {
      setError(err.status === 409 ? 'An account with that email already exists.' :
        err.status === 429 ? 'Too many attempts. Please try again later.' :
        err.status === 400 ? (err.message || 'Check your account details.') :
        'Account creation is unavailable. Please try again later.')
    } finally {
      setLoading(false)
    }
  }

  return <div className="login">
    <div className="login-brand">
      <div className="brand bright">◉ xG <strong>Insights</strong></div>
      <div className="login-message">
        <span className="eyebrow">BUILT FOR THE TOUCHLINE</span>
        <h1>Turn every shot into a smarter decision.</h1>
        <p>One workspace for expected goals, player trends, and match-day insights.</p>
        <div className="pitch">⚽  ─ ─ ─  ⚽  ─ ─ ─  ⚽</div>
      </div>
      <small>THE COACH'S ANALYTICS WORKSPACE</small>
    </div>
    <div className="login-form">
      <form onSubmit={submit}>
        <span className="eyebrow">GET STARTED</span>
        <h2>Create your account</h2>
        <p>Join xG Insights to access match and player analytics.</p>
        <label>Full name<input autoComplete="name" required maxLength={150} value={fullName} onChange={e => setFullName(e.target.value)} placeholder="Your name" /></label>
        <label>Email address<input type="email" autoComplete="email" required value={email} onChange={e => setEmail(e.target.value)} placeholder="coach@club.com" /></label>
        <label>Password<input type="password" autoComplete="new-password" required minLength={8} value={password} onChange={e => setPassword(e.target.value)} placeholder="At least 8 characters" /></label>
        <label>Confirm password<input type="password" autoComplete="new-password" required value={confirmation} onChange={e => setConfirmation(e.target.value)} placeholder="Re-enter your password" /></label>
        {!enabled && <p className="hint" role="status">Self-registration is not available yet. Contact your team administrator for access.</p>}
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={!enabled || loading}>{loading ? 'Creating account…' : 'Create Account →'}</button>
        <button className="demo" type="button" onClick={onBack} disabled={loading}>Already have an account? Log in →</button>
      </form>
    </div>
  </div>
}
