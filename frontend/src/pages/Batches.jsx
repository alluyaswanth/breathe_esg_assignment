import { useEffect, useState } from 'react'
import { batches as batchesApi } from '../api'
import { CheckCircle, AlertCircle, Clock, XCircle, AlertTriangle, ChevronDown, ChevronUp } from 'lucide-react'

const STATUS_CONFIG = {
  completed: { color: 'var(--accent)', Icon: CheckCircle },
  partial: { color: 'var(--warn)', Icon: AlertTriangle },
  failed: { color: 'var(--danger)', Icon: XCircle },
  processing: { color: 'var(--info)', Icon: Clock },
  pending: { color: 'var(--text3)', Icon: Clock },
}

const SOURCE_LABELS = {
  sap_idoc: 'SAP IDoc',
  utility_csv: 'Utility CSV',
  travel_csv: 'Travel CSV',
}

function StatusBadge({ status }) {
  const cfg = STATUS_CONFIG[status] || STATUS_CONFIG.pending
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '2px 8px', borderRadius: 3, background: `${cfg.color}18`, color: cfg.color, fontSize: 11, fontWeight: 500 }}>
      <cfg.Icon size={10} /> {status}
    </span>
  )
}

export default function Batches() {
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [expanded, setExpanded] = useState(null)
  const [errors, setErrors] = useState({})

  useEffect(() => {
    batchesApi.list().then(r => {
      setItems(r.data.results || r.data)
      setLoading(false)
    }).catch(() => setLoading(false))
  }, [])

  const toggleExpand = async (id) => {
    if (expanded === id) { setExpanded(null); return }
    setExpanded(id)
    if (!errors[id]) {
      try {
        const r = await batchesApi.errors(id)
        setErrors(prev => ({ ...prev, [id]: r.data }))
      } catch { setErrors(prev => ({ ...prev, [id]: [] })) }
    }
  }

  const fmtDate = d => d ? new Date(d).toLocaleString('en-IN', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—'

  return (
    <div>
      <div style={{ marginBottom: 24 }}>
        <h1 style={{ fontSize: 20, fontWeight: 600, marginBottom: 4 }}>Ingestion History</h1>
        <p style={{ color: 'var(--text2)', fontSize: 13 }}>{items.length} batches ingested</p>
      </div>

      {loading ? (
        <div style={{ color: 'var(--text2)' }}>Loading…</div>
      ) : items.length === 0 ? (
        <div style={{ color: 'var(--text3)', padding: 32, textAlign: 'center', background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8 }}>
          No batches yet — <a href="/upload">ingest some data</a>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {items.map(b => (
            <div key={b.id} style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8, overflow: 'hidden' }}>
              <div style={{ padding: '14px 18px', display: 'grid', gridTemplateColumns: '1fr 120px 80px 80px 80px 100px 32px', alignItems: 'center', gap: 12 }}>
                <div>
                  <div style={{ fontSize: 13, fontWeight: 500, marginBottom: 2 }}>{b.original_filename || 'Unnamed file'}</div>
                  <div style={{ fontSize: 11, color: 'var(--text3)', fontFamily: 'var(--mono)' }}>{b.id}</div>
                </div>
                <div>
                  <div style={{ fontSize: 11, color: 'var(--text3)', marginBottom: 2 }}>Source</div>
                  <div style={{ fontSize: 12, color: 'var(--text2)' }}>{SOURCE_LABELS[b.source_type] || b.source_type}</div>
                </div>
                <div>
                  <div style={{ fontSize: 11, color: 'var(--text3)', marginBottom: 2 }}>Total</div>
                  <div style={{ fontSize: 13, fontFamily: 'var(--mono)' }}>{b.row_count_raw}</div>
                </div>
                <div>
                  <div style={{ fontSize: 11, color: 'var(--text3)', marginBottom: 2 }}>Created</div>
                  <div style={{ fontSize: 13, fontFamily: 'var(--mono)', color: 'var(--accent)' }}>{b.row_count_success}</div>
                </div>
                <div>
                  <div style={{ fontSize: 11, color: 'var(--text3)', marginBottom: 2 }}>Failed</div>
                  <div style={{ fontSize: 13, fontFamily: 'var(--mono)', color: b.row_count_failed > 0 ? 'var(--warn)' : 'var(--text3)' }}>{b.row_count_failed}</div>
                </div>
                <div>
                  <StatusBadge status={b.status} />
                </div>
                <button onClick={() => toggleExpand(b.id)} style={{ background: 'none', color: 'var(--text3)', padding: 4, cursor: 'pointer', display: 'flex', alignItems: 'center' }}>
                  {expanded === b.id ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
                </button>
              </div>

              {expanded === b.id && (
                <div style={{ borderTop: '1px solid var(--border)', padding: '14px 18px', background: 'var(--surface2)' }}>
                  <div style={{ fontSize: 11, color: 'var(--text3)', marginBottom: 8 }}>
                    Ingested by <span style={{ color: 'var(--text2)' }}>{b.uploaded_by_name}</span> on {fmtDate(b.uploaded_at)}
                  </div>
                  {(errors[b.id] || []).length > 0 ? (
                    <>
                      <div style={{ fontSize: 12, color: 'var(--warn)', marginBottom: 8 }}>
                        {errors[b.id].length} parse error{errors[b.id].length !== 1 ? 's' : ''}
                      </div>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 4, maxHeight: 200, overflowY: 'auto' }}>
                        {errors[b.id].map((e, i) => (
                          <div key={i} style={{ padding: '6px 10px', background: 'rgba(240,80,80,0.08)', border: '1px solid rgba(240,80,80,0.15)', borderRadius: 4, fontSize: 11 }}>
                            <span style={{ color: 'var(--text3)' }}>Row {e.row}:</span> <span style={{ color: 'var(--danger)' }}>{e.error_detail}</span>
                          </div>
                        ))}
                      </div>
                    </>
                  ) : (
                    <div style={{ fontSize: 12, color: 'var(--text3)' }}>No parse errors for this batch.</div>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
