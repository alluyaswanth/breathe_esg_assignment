import { useEffect, useState, useCallback } from 'react'
import { records as recordsApi } from '../api'
import { CheckCircle, Flag, XCircle, Lock, AlertTriangle, ChevronDown, ChevronUp, Filter } from 'lucide-react'

const SCOPES = { 1: { label: 'S1', color: 'var(--scope1)' }, 2: { label: 'S2', color: 'var(--scope2)' }, 3: { label: 'S3', color: 'var(--scope3)' } }
const STATUS_COLORS = { pending: 'var(--text3)', approved: 'var(--accent)', flagged: 'var(--warn)', rejected: 'var(--danger)', locked: 'var(--info)' }

function Badge({ value, color }) {
  return <span style={{ padding: '2px 8px', borderRadius: 3, background: `${color}22`, color, fontSize: 11, fontWeight: 500, fontFamily: 'var(--mono)' }}>{value}</span>
}

function ActionBtn({ onClick, color, icon: Icon, label, disabled }) {
  return (
    <button onClick={onClick} disabled={disabled} title={label} style={{ padding: '4px 8px', background: 'var(--surface2)', border: `1px solid ${color}44`, borderRadius: 4, color, fontSize: 11, cursor: disabled ? 'not-allowed' : 'pointer', display: 'flex', alignItems: 'center', gap: 4, opacity: disabled ? 0.4 : 1, transition: 'background 0.1s' }}>
      <Icon size={12} /> {label}
    </button>
  )
}

function ReviewNoteModal({ open, onClose, onSubmit, action }) {
  const [note, setNote] = useState('')
  if (!open) return null
  return (
    <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.7)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000 }}>
      <div style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8, padding: 24, width: 400 }}>
        <h3 style={{ marginBottom: 12, fontSize: 14 }}>{action === 'flag' ? 'Flag record' : 'Reject record'}</h3>
        <textarea value={note} onChange={e => setNote(e.target.value)} placeholder="Add a note explaining this decision…" style={{ width: '100%', minHeight: 80, resize: 'vertical', marginBottom: 16 }} />
        <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
          <button onClick={onClose} style={{ padding: '7px 16px', background: 'var(--surface2)', border: '1px solid var(--border)', borderRadius: 5, color: 'var(--text2)', cursor: 'pointer' }}>Cancel</button>
          <button onClick={() => { onSubmit(note); setNote('') }} style={{ padding: '7px 16px', background: action === 'flag' ? 'var(--warn)' : 'var(--danger)', border: 'none', borderRadius: 5, color: '#000', fontWeight: 600, cursor: 'pointer' }}>Confirm</button>
        </div>
      </div>
    </div>
  )
}

export default function ReviewTable() {
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState(new Set())
  const [filters, setFilters] = useState({ review_status: 'pending', scope: '', source_type: '', anomaly: '' })
  const [modal, setModal] = useState(null) // { action, id } or null
  const [expandedRow, setExpandedRow] = useState(null)
  const [pagination, setPagination] = useState({ count: 0, next: null, prev: null, page: 1 })

  const loadRows = useCallback(async () => {
    setLoading(true)
    const params = { ...filters }
    Object.keys(params).forEach(k => { if (!params[k]) delete params[k] })
    try {
      const r = await recordsApi.list(params)
      setRows(r.data.results || r.data)
      setPagination(p => ({ ...p, count: r.data.count || 0 }))
    } catch {}
    setLoading(false)
  }, [filters])

  useEffect(() => { loadRows() }, [loadRows])

  const doReview = async (id, action, notes = '') => {
    await recordsApi.review(id, { action, notes })
    setRows(prev => prev.map(r => r.id === id ? { ...r, review_status: action === 'approve' ? 'approved' : action === 'flag' ? 'flagged' : action === 'reject' ? 'rejected' : 'locked' } : r))
    setModal(null)
  }

  const bulkAction = async (action) => {
    const ids = [...selected]
    await recordsApi.bulkReview({ action, record_ids: ids })
    const newStatus = action === 'approve' ? 'approved' : action === 'flag' ? 'flagged' : action === 'reject' ? 'rejected' : 'locked'
    setRows(prev => prev.map(r => ids.includes(r.id) ? { ...r, review_status: newStatus } : r))
    setSelected(new Set())
  }

  const toggleSelect = id => setSelected(prev => { const n = new Set(prev); n.has(id) ? n.delete(id) : n.add(id); return n })
  const selectAll = () => selected.size === rows.length ? setSelected(new Set()) : setSelected(new Set(rows.map(r => r.id)))

  const fmtDate = d => d ? new Date(d).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' }) : '—'
  const fmtCo2 = v => v != null ? `${parseFloat(v).toFixed(2)}` : '—'

  return (
    <div>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 20 }}>
        <div>
          <h1 style={{ fontSize: 20, fontWeight: 600, marginBottom: 2 }}>Review Queue</h1>
          <p style={{ color: 'var(--text2)', fontSize: 13 }}>{pagination.count} records · {selected.size} selected</p>
        </div>
        {selected.size > 0 && (
          <div style={{ display: 'flex', gap: 8 }}>
            <ActionBtn onClick={() => bulkAction('approve')} color="var(--accent)" icon={CheckCircle} label="Approve all" />
            <ActionBtn onClick={() => bulkAction('flag')} color="var(--warn)" icon={Flag} label="Flag all" />
            <ActionBtn onClick={() => bulkAction('lock')} color="var(--info)" icon={Lock} label="Lock all" />
          </div>
        )}
      </div>

      {/* Filters */}
      <div style={{ display: 'flex', gap: 10, marginBottom: 16, flexWrap: 'wrap' }}>
        {[
          ['review_status', [['', 'All Statuses'], ['pending', 'Pending'], ['approved', 'Approved'], ['flagged', 'Flagged'], ['rejected', 'Rejected'], ['locked', 'Locked']]],
          ['scope', [['', 'All Scopes'], ['1', 'Scope 1'], ['2', 'Scope 2'], ['3', 'Scope 3']]],
          ['source_type', [['', 'All Sources'], ['sap_idoc', 'SAP'], ['utility_csv', 'Utility'], ['travel_csv', 'Travel']]],
          ['anomaly', [['', 'All Records'], ['true', 'Anomalies only']]],
        ].map(([key, opts]) => (
          <select key={key} value={filters[key]} onChange={e => setFilters(f => ({ ...f, [key]: e.target.value }))}
            style={{ fontSize: 12, padding: '6px 10px' }}>
            {opts.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        ))}
      </div>

      <div style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8, overflow: 'hidden' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
          <thead>
            <tr style={{ borderBottom: '1px solid var(--border)' }}>
              <th style={{ padding: '10px 12px', textAlign: 'left', width: 32 }}>
                <input type="checkbox" checked={selected.size === rows.length && rows.length > 0} onChange={selectAll} />
              </th>
              {['Scope', 'Category', 'Date', 'Facility', 'Raw Qty', 'CO₂e (kg)', 'Source', 'Status', 'Flags', 'Actions'].map(h => (
                <th key={h} style={{ padding: '10px 12px', textAlign: 'left', color: 'var(--text3)', fontWeight: 500, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.06em', whiteSpace: 'nowrap' }}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr><td colSpan={11} style={{ padding: 32, textAlign: 'center', color: 'var(--text2)' }}>Loading…</td></tr>
            ) : rows.length === 0 ? (
              <tr><td colSpan={11} style={{ padding: 32, textAlign: 'center', color: 'var(--text3)' }}>No records match the current filters</td></tr>
            ) : rows.map(row => (
              <>
                <tr key={row.id} style={{ borderBottom: '1px solid var(--border)', background: selected.has(row.id) ? 'rgba(124,252,110,0.04)' : 'transparent', cursor: 'pointer' }}
                  onMouseEnter={e => e.currentTarget.style.background = selected.has(row.id) ? 'rgba(124,252,110,0.04)' : 'var(--surface2)'}
                  onMouseLeave={e => e.currentTarget.style.background = selected.has(row.id) ? 'rgba(124,252,110,0.04)' : 'transparent'}
                >
                  <td style={{ padding: '8px 12px' }} onClick={e => e.stopPropagation()}>
                    <input type="checkbox" checked={selected.has(row.id)} onChange={() => toggleSelect(row.id)} />
                  </td>
                  <td style={{ padding: '8px 12px' }}>
                    <Badge value={SCOPES[row.scope]?.label} color={SCOPES[row.scope]?.color} />
                  </td>
                  <td style={{ padding: '8px 12px', color: 'var(--text2)', maxWidth: 160, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={row.category_display}>{row.category_display}</td>
                  <td style={{ padding: '8px 12px', fontFamily: 'var(--mono)', color: 'var(--text2)' }}>{fmtDate(row.activity_date)}</td>
                  <td style={{ padding: '8px 12px', color: 'var(--text2)', maxWidth: 120, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{row.facility_name || row.facility_code || '—'}</td>
                  <td style={{ padding: '8px 12px', fontFamily: 'var(--mono)' }}>{row.raw_quantity != null ? `${parseFloat(row.raw_quantity).toFixed(2)} ${row.raw_unit}` : '—'}</td>
                  <td style={{ padding: '8px 12px', fontFamily: 'var(--mono)', fontWeight: 500 }}>{fmtCo2(row.co2e_kg)}</td>
                  <td style={{ padding: '8px 12px', color: 'var(--text3)' }}>{row.batch_source_type?.replace('_', ' ')}</td>
                  <td style={{ padding: '8px 12px' }}>
                    <Badge value={row.review_status} color={STATUS_COLORS[row.review_status] || 'var(--text3)'} />
                  </td>
                  <td style={{ padding: '8px 12px' }}>
                    {row.has_anomaly && <span title={row.anomaly_reason}><AlertTriangle size={13} color="var(--warn)" /></span>}
                  </td>
                  <td style={{ padding: '8px 12px' }} onClick={e => e.stopPropagation()}>
                    {!row.is_locked && (
                      <div style={{ display: 'flex', gap: 4 }}>
                        <ActionBtn onClick={() => doReview(row.id, 'approve')} color="var(--accent)" icon={CheckCircle} label="✓" disabled={row.review_status === 'approved'} />
                        <ActionBtn onClick={() => setModal({ action: 'flag', id: row.id })} color="var(--warn)" icon={Flag} label="⚑" disabled={row.review_status === 'flagged'} />
                        <ActionBtn onClick={() => setModal({ action: 'reject', id: row.id })} color="var(--danger)" icon={XCircle} label="✕" disabled={row.review_status === 'rejected'} />
                        {row.review_status === 'approved' && (
                          <ActionBtn onClick={() => doReview(row.id, 'lock')} color="var(--info)" icon={Lock} label="🔒" />
                        )}
                      </div>
                    )}
                    {row.is_locked && <Badge value="locked" color="var(--info)" />}
                  </td>
                </tr>
                {row.has_anomaly && row.anomaly_reason && (
                  <tr key={`${row.id}-anomaly`} style={{ borderBottom: '1px solid var(--border)', background: 'rgba(240,180,41,0.04)' }}>
                    <td colSpan={11} style={{ padding: '4px 56px', fontSize: 11, color: 'var(--warn)' }}>
                      ⚠ {row.anomaly_reason}
                    </td>
                  </tr>
                )}
              </>
            ))}
          </tbody>
        </table>
      </div>

      <ReviewNoteModal
        open={!!modal}
        action={modal?.action}
        onClose={() => setModal(null)}
        onSubmit={note => doReview(modal.id, modal.action, note)}
      />
    </div>
  )
}
