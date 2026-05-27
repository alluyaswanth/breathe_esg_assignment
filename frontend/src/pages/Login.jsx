import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { auth } from '../api'
import { Leaf, AlertCircle } from 'lucide-react'

export default function Login() {
  const navigate = useNavigate()
  const [u, setU] = useState('')
  const [p, setP] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setLoading(true); setError('')
    try {
      const r = await auth.login(u, p)
      localStorage.setItem('token', r.data.token)
      navigate('/')
    } catch {
      setError('Invalid credentials')
    } finally { setLoading(false) }
  }

  return (
    <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', background: 'var(--bg)' }}>
      <div style={{ width: 360 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 40, justifyContent: 'center' }}>
          <Leaf size={24} color="var(--accent)" />
          <span style={{ fontSize: 20, fontWeight: 600, letterSpacing: '-0.4px' }}>Breathe ESG</span>
        </div>
        <div style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8, padding: 32 }}>
          <h2 style={{ marginBottom: 24, fontSize: 16, fontWeight: 500 }}>Sign in to your workspace</h2>
          <form onSubmit={submit}>
            <div style={{ marginBottom: 16 }}>
              <label style={{ display: 'block', marginBottom: 6, fontSize: 12, color: 'var(--text2)' }}>Username</label>
              <input value={u} onChange={e => setU(e.target.value)} style={{ width: '100%' }} placeholder="analyst" autoFocus />
            </div>
            <div style={{ marginBottom: 24 }}>
              <label style={{ display: 'block', marginBottom: 6, fontSize: 12, color: 'var(--text2)' }}>Password</label>
              <input type="password" value={p} onChange={e => setP(e.target.value)} style={{ width: '100%' }} placeholder="••••••••" />
            </div>
            {error && (
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, color: 'var(--danger)', fontSize: 13, marginBottom: 16 }}>
                <AlertCircle size={14} /> {error}
              </div>
            )}
            <button type="submit" disabled={loading} style={{ width: '100%', padding: '10px', background: 'var(--accent)', color: '#0e0f0d', fontWeight: 600, borderRadius: 6, fontSize: 14, opacity: loading ? 0.6 : 1, cursor: loading ? 'not-allowed' : 'pointer' }}>
              {loading ? 'Signing in…' : 'Sign in'}
            </button>
          </form>
          <div style={{ marginTop: 20, padding: 12, background: 'var(--surface2)', borderRadius: 6, fontSize: 12, color: 'var(--text2)' }}>
            Demo: <span style={{ fontFamily: 'var(--mono)' }}>analyst</span> / <span style={{ fontFamily: 'var(--mono)' }}>demo1234</span>
          </div>
        </div>
      </div>
    </div>
  )
}
