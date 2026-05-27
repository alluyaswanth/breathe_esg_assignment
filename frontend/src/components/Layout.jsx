import { Outlet, NavLink, useNavigate } from 'react-router-dom'
import { LayoutDashboard, ClipboardCheck, Upload, Database, LogOut, Leaf } from 'lucide-react'
import { useState, useEffect } from 'react'
import { auth } from '../api'

function NavItem({ to, icon: Icon, label }) {
  return (
    <NavLink to={to} end={to === '/'} style={({ isActive }) => ({
      display: 'flex', alignItems: 'center', gap: 10,
      padding: '9px 20px', fontSize: 13,
      color: isActive ? 'var(--accent)' : 'var(--text2)',
      background: isActive ? 'rgba(124,252,110,0.06)' : 'transparent',
      borderLeft: isActive ? '2px solid var(--accent)' : '2px solid transparent',
      transition: 'all 0.15s', textDecoration: 'none',
    })}>
      <Icon size={15} /> {label}
    </NavLink>
  )
}

export default function Layout() {
  const navigate = useNavigate()
  const [user, setUser] = useState(null)
  useEffect(() => { auth.me().then(r => setUser(r.data)).catch(() => {}) }, [])

  return (
    <div style={{ display: 'flex', height: '100vh', overflow: 'hidden' }}>
      <nav style={{ width: 220, background: 'var(--surface)', borderRight: '1px solid var(--border)', display: 'flex', flexDirection: 'column', flexShrink: 0 }}>
        <div style={{ padding: '20px 20px 16px', borderBottom: '1px solid var(--border)', display: 'flex', alignItems: 'center', gap: 8 }}>
          <Leaf size={18} color="var(--accent)" />
          <div>
            <div style={{ fontSize: 15, fontWeight: 600 }}>Breathe ESG</div>
            <div style={{ fontSize: 10, color: 'var(--text3)', letterSpacing: '0.08em', textTransform: 'uppercase' }}>Emissions Platform</div>
          </div>
        </div>
        <div style={{ flex: 1, padding: '12px 0' }}>
          <NavItem to="/" icon={LayoutDashboard} label="Dashboard" />
          <NavItem to="/review" icon={ClipboardCheck} label="Review Queue" />
          <NavItem to="/upload" icon={Upload} label="Ingest Data" />
          <NavItem to="/batches" icon={Database} label="Batch History" />
        </div>
        <div style={{ padding: '10px 20px' }}>
          <button onClick={() => { localStorage.removeItem('token'); navigate('/login') }}
            style={{ display: 'flex', alignItems: 'center', gap: 8, width: '100%', padding: '8px 0', background: 'none', color: 'var(--text3)', fontSize: 13, cursor: 'pointer' }}>
            <LogOut size={14} /> Sign out
          </button>
        </div>
      </nav>
      <div style={{ flex: 1, overflow: 'auto', display: 'flex', flexDirection: 'column' }}>
        <div style={{ padding: '10px 24px', borderBottom: '1px solid var(--border)', background: 'var(--surface)', display: 'flex', justifyContent: 'space-between', fontSize: 12, color: 'var(--text2)' }}>
          <span>{user?.tenant?.name ?? '—'} &nbsp;·&nbsp; {user?.role ?? ''}</span>
          <span style={{ fontFamily: 'var(--mono)', fontSize: 11 }}>{user?.user?.full_name || user?.user?.username}</span>
        </div>
        <div style={{ padding: 24, flex: 1 }}><Outlet /></div>
      </div>
    </div>
  )
}
