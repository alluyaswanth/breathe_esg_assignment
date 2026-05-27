import { useEffect, useState } from 'react'
import { records } from '../api'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, PieChart, Pie, Cell } from 'recharts'
import { AlertTriangle, CheckCircle, Clock, Lock, TrendingUp, Zap, Plane } from 'lucide-react'

const fmt = n => n >= 1000 ? `${(n/1000).toFixed(1)}k` : n?.toFixed(1) ?? '—'
const fmtCo2 = kg => kg >= 1000000 ? `${(kg/1000000).toFixed(2)} tCO2e` : kg >= 1000 ? `${(kg/1000).toFixed(1)} tCO2e` : `${kg?.toFixed(0)} kgCO2e`

function Stat({ label, value, sub, color, icon: Icon }) {
  return (
    <div style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8, padding: '18px 20px', display: 'flex', flexDirection: 'column', gap: 4 }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 }}>
        <span style={{ fontSize: 11, color: 'var(--text3)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>{label}</span>
        {Icon && <Icon size={14} color={color || 'var(--text3)'} />}
      </div>
      <div style={{ fontSize: 26, fontWeight: 600, fontFamily: 'var(--mono)', color: color || 'var(--text)', letterSpacing: '-0.5px' }}>{value}</div>
      {sub && <div style={{ fontSize: 12, color: 'var(--text3)' }}>{sub}</div>}
    </div>
  )
}

export default function Dashboard() {
  const [stats, setStats] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    records.stats().then(r => { setStats(r.data); setLoading(false) }).catch(() => setLoading(false))
  }, [])

  if (loading) return <div style={{ color: 'var(--text2)' }}>Loading…</div>
  if (!stats) return <div style={{ color: 'var(--danger)' }}>Failed to load dashboard</div>

  const scopeData = [
    { name: 'Scope 1', value: stats.scope1_co2e_kg / 1000, color: 'var(--scope1)' },
    { name: 'Scope 2', value: stats.scope2_co2e_kg / 1000, color: 'var(--scope2)' },
    { name: 'Scope 3', value: stats.scope3_co2e_kg / 1000, color: 'var(--scope3)' },
  ]

  const reviewData = [
    { name: 'Pending', value: stats.pending_count, color: 'var(--text2)' },
    { name: 'Approved', value: stats.approved_count, color: 'var(--accent)' },
    { name: 'Flagged', value: stats.flagged_count, color: 'var(--warn)' },
    { name: 'Locked', value: stats.locked_count, color: 'var(--info)' },
  ]

  const pct = (a, b) => b > 0 ? Math.round(a / b * 100) : 0

  return (
    <div>
      <div style={{ marginBottom: 24 }}>
        <h1 style={{ fontSize: 20, fontWeight: 600, marginBottom: 4 }}>Emissions Overview</h1>
        <p style={{ color: 'var(--text2)', fontSize: 13 }}>{stats.total_records} records across {stats.batches_count} ingestion batches</p>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 12, marginBottom: 24 }}>
        <Stat label="Total CO₂e" value={fmtCo2(stats.total_co2e_kg)} icon={TrendingUp} color="var(--accent)" />
        <Stat label="Scope 1" value={fmtCo2(stats.scope1_co2e_kg)} sub="Direct emissions" icon={Zap} color="var(--scope1)" />
        <Stat label="Scope 2" value={fmtCo2(stats.scope2_co2e_kg)} sub="Purchased electricity" icon={Zap} color="var(--scope2)" />
        <Stat label="Scope 3" value={fmtCo2(stats.scope3_co2e_kg)} sub="Value chain" icon={Plane} color="var(--scope3)" />
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 12, marginBottom: 32 }}>
        <Stat label="Pending Review" value={stats.pending_count} icon={Clock} color="var(--text2)" />
        <Stat label="Approved" value={stats.approved_count} sub={`${pct(stats.approved_count, stats.total_records)}% of total`} icon={CheckCircle} color="var(--accent)" />
        <Stat label="Flagged" value={stats.flagged_count} sub="Need attention" icon={AlertTriangle} color="var(--warn)" />
        <Stat label="Anomalies" value={stats.anomaly_count} sub="Auto-detected" icon={AlertTriangle} color="var(--danger)" />
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
        <div style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8, padding: 20 }}>
          <h3 style={{ fontSize: 13, fontWeight: 500, marginBottom: 16, color: 'var(--text2)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>Emissions by Scope (tCO₂e)</h3>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={scopeData}>
              <XAxis dataKey="name" tick={{ fill: 'var(--text2)', fontSize: 12 }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fill: 'var(--text3)', fontSize: 11 }} axisLine={false} tickLine={false} />
              <Tooltip
                contentStyle={{ background: 'var(--surface2)', border: '1px solid var(--border)', borderRadius: 6, fontSize: 12 }}
                formatter={v => [`${v?.toFixed(2)} tCO₂e`]}
              />
              <Bar dataKey="value" radius={[4,4,0,0]}>
                {scopeData.map((e, i) => <Cell key={i} fill={e.color} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8, padding: 20 }}>
          <h3 style={{ fontSize: 13, fontWeight: 500, marginBottom: 16, color: 'var(--text2)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>Review Status</h3>
          <ResponsiveContainer width="100%" height={200}>
            <PieChart>
              <Pie data={reviewData.filter(d => d.value > 0)} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={50} outerRadius={80}>
                {reviewData.filter(d => d.value > 0).map((e, i) => <Cell key={i} fill={e.color} />)}
              </Pie>
              <Tooltip contentStyle={{ background: 'var(--surface2)', border: '1px solid var(--border)', borderRadius: 6, fontSize: 12 }} />
            </PieChart>
          </ResponsiveContainer>
          <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', justifyContent: 'center', marginTop: 8 }}>
            {reviewData.map(d => (
              <span key={d.name} style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 12, color: 'var(--text2)' }}>
                <span style={{ width: 8, height: 8, borderRadius: '50%', background: d.color, display: 'inline-block' }} />
                {d.name} ({d.value})
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
