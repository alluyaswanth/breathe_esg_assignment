import { useState, useRef } from 'react'
import { batches } from '../api'
import { Upload as UploadIcon, CheckCircle, AlertTriangle, FileText, X } from 'lucide-react'

const SOURCE_TYPES = [
  { value: 'sap_idoc', label: 'SAP Flat File', desc: 'IDoc / MM60 / ME2N CSV export from SAP. Semicolon-delimited. Handles German column headers and date formats.', scope: 'Scope 1 & 3' },
  { value: 'utility_csv', label: 'Utility Portal CSV', desc: 'Portal CSV export from BESCOM, MSEDCL, Tata Power, or similar. Includes meter-level electricity consumption.', scope: 'Scope 2' },
  { value: 'travel_csv', label: 'Corporate Travel CSV', desc: 'Concur / Navan standard accounting extract. Flights, hotels, ground transport with automatic distance estimation.', scope: 'Scope 3' },
]

const SAMPLE_FILES = {
  sap_idoc: `Posting Date;Plant;Cost Center;Material;Material Description;Quantity;Unit;Movement Type;PO Number
01.03.2024;IN01;CC-OPS;DIESEL-HSD;High Speed Diesel (HSD);1250,5;L;261;PO-2024-010
05.03.2024;IN01;CC-OPS;DIESEL-HSD;High Speed Diesel (HSD);980,0;L;261;PO-2024-010
10.03.2024;IN02;CC-MFG;NATURAL GAS;Natural Gas Supply;4500,0;M3;261;PO-2024-011
15.03.2024;IN01;CC-OPS;DIESEL-HSD;High Speed Diesel (HSD);1100,0;L;261;PO-2024-010
20.03.2024;IN02;CC-MFG;DIESEL-HSD;High Speed Diesel (HSD) - DG Set;750,0;L;201;`,

  utility_csv: `Account Number;Meter No;Site Name;From Date;To Date;Units Consumed;Unit;Tariff
ACC-001;MTR-BLR-001;Bangalore Office - Block A;01/03/2024;31/03/2024;46100;kWh;HT Commercial
ACC-001;MTR-BLR-002;Bangalore Office - Block B;01/03/2024;31/03/2024;19200;kWh;HT Commercial
ACC-002;MTR-HYD-001;Hyderabad Warehouse;17/02/2024;16/03/2024;33800;kWh;Industrial
ACC-003;MTR-MUM-001;Mumbai Office;01/03/2024;31/03/2024;29400;kWh;HT Commercial`,

  travel_csv: `Employee Name,Employee ID,Transaction Date,Expense Type,Vendor Name,Origin,Destination,Class of Service,Distance (km),Nights,Amount,Currency,Cost Center
Vikram Anand,EMP006,2024-03-05,AIRFARE,IndiGo,BLR,DEL,Economy,,,,INR,CC-SALES
Ananya Roy,EMP007,2024-03-08,AIRFARE,Air India,BOM,LHR,Business,,,,INR,CC-EXEC
Vikram Anand,EMP006,2024-03-10,HOTEL,Taj Palace Delhi,,,,,2,18000,INR,CC-SALES
Meera Krishnan,EMP008,2024-03-12,CAR RENTAL,Zoomcar,,,,220,,4500,INR,CC-OPS
Ananya Roy,EMP007,2024-03-15,AIRFARE,British Airways,LHR,SFO,Business,,,,USD,CC-EXEC`,
}

export default function Upload() {
  const [sourceType, setSourceType] = useState('sap_idoc')
  const [countryCode, setCountryCode] = useState('IN')
  const [file, setFile] = useState(null)
  const [result, setResult] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState('')
  const fileRef = useRef()

  const downloadSample = () => {
    const content = SAMPLE_FILES[sourceType]
    const blob = new Blob([content], { type: 'text/csv' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `sample_${sourceType}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  const submit = async () => {
    if (!file) { setError('Please select a file'); return }
    setUploading(true); setError(''); setResult(null)
    const fd = new FormData()
    fd.append('source_type', sourceType)
    fd.append('country_code', countryCode)
    fd.append('file', file)
    try {
      const r = await batches.upload(fd)
      setResult(r.data)
      setFile(null)
    } catch (e) {
      setError(e.response?.data?.error || 'Upload failed')
    } finally { setUploading(false) }
  }

  const selected = SOURCE_TYPES.find(s => s.value === sourceType)

  return (
    <div style={{ maxWidth: 720 }}>
      <div style={{ marginBottom: 24 }}>
        <h1 style={{ fontSize: 20, fontWeight: 600, marginBottom: 4 }}>Ingest Data</h1>
        <p style={{ color: 'var(--text2)', fontSize: 13 }}>Upload emission source files for processing and normalization.</p>
      </div>

      {/* Source type picker */}
      <div style={{ marginBottom: 24 }}>
        <label style={{ display: 'block', marginBottom: 10, fontSize: 12, color: 'var(--text3)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>Data Source</label>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {SOURCE_TYPES.map(s => (
            <div key={s.value} onClick={() => setSourceType(s.value)}
              style={{ padding: '14px 16px', border: `1px solid ${sourceType === s.value ? 'var(--accent)' : 'var(--border)'}`, borderRadius: 8, cursor: 'pointer', background: sourceType === s.value ? 'rgba(124,252,110,0.04)' : 'var(--surface)', transition: 'all 0.15s', display: 'flex', alignItems: 'flex-start', gap: 12 }}>
              <div style={{ width: 16, height: 16, borderRadius: '50%', border: `2px solid ${sourceType === s.value ? 'var(--accent)' : 'var(--border)'}`, background: sourceType === s.value ? 'var(--accent)' : 'transparent', flexShrink: 0, marginTop: 2 }} />
              <div style={{ flex: 1 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 2 }}>
                  <span style={{ fontWeight: 500, fontSize: 13 }}>{s.label}</span>
                  <span style={{ fontSize: 10, padding: '1px 6px', borderRadius: 3, background: 'var(--surface2)', color: 'var(--text3)', fontFamily: 'var(--mono)' }}>{s.scope}</span>
                </div>
                <div style={{ fontSize: 12, color: 'var(--text2)' }}>{s.desc}</div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Country code (relevant for utility) */}
      {sourceType === 'utility_csv' && (
        <div style={{ marginBottom: 20 }}>
          <label style={{ display: 'block', marginBottom: 6, fontSize: 12, color: 'var(--text3)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>Grid Region (for emission factor)</label>
          <select value={countryCode} onChange={e => setCountryCode(e.target.value)}>
            <option value="IN">India (0.82 kgCO₂e/kWh)</option>
            <option value="GB">United Kingdom (0.233 kgCO₂e/kWh)</option>
            <option value="US">United States (0.386 kgCO₂e/kWh)</option>
            <option value="DE">Germany (0.385 kgCO₂e/kWh)</option>
          </select>
        </div>
      )}

      {/* File upload */}
      <div style={{ marginBottom: 20 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 8 }}>
          <label style={{ fontSize: 12, color: 'var(--text3)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>File</label>
          <button onClick={downloadSample} style={{ fontSize: 11, color: 'var(--accent)', background: 'none', padding: '3px 8px', border: '1px solid var(--accent)44', borderRadius: 4, cursor: 'pointer' }}>
            ↓ Download sample CSV
          </button>
        </div>
        <div
          onClick={() => fileRef.current?.click()}
          onDragOver={e => e.preventDefault()}
          onDrop={e => { e.preventDefault(); setFile(e.dataTransfer.files[0]) }}
          style={{ border: `2px dashed ${file ? 'var(--accent)' : 'var(--border)'}`, borderRadius: 8, padding: '28px 20px', textAlign: 'center', cursor: 'pointer', background: file ? 'rgba(124,252,110,0.03)' : 'var(--surface)', transition: 'all 0.2s' }}>
          <input ref={fileRef} type="file" accept=".csv,.txt" style={{ display: 'none' }} onChange={e => setFile(e.target.files[0])} />
          {file ? (
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 10 }}>
              <FileText size={18} color="var(--accent)" />
              <span style={{ fontSize: 13, color: 'var(--accent)' }}>{file.name}</span>
              <span style={{ fontSize: 11, color: 'var(--text3)' }}>({(file.size / 1024).toFixed(1)} KB)</span>
              <button onClick={e => { e.stopPropagation(); setFile(null) }} style={{ background: 'none', color: 'var(--text3)', padding: '2px', cursor: 'pointer' }}>
                <X size={14} />
              </button>
            </div>
          ) : (
            <div>
              <UploadIcon size={24} color="var(--text3)" style={{ marginBottom: 8 }} />
              <div style={{ fontSize: 13, color: 'var(--text2)', marginBottom: 4 }}>Drop a CSV here or click to browse</div>
              <div style={{ fontSize: 11, color: 'var(--text3)' }}>.csv or .txt files up to 10MB</div>
            </div>
          )}
        </div>
      </div>

      {error && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, color: 'var(--danger)', fontSize: 13, marginBottom: 16, padding: '10px 14px', background: 'rgba(240,80,80,0.08)', borderRadius: 6, border: '1px solid rgba(240,80,80,0.2)' }}>
          <AlertTriangle size={14} /> {error}
        </div>
      )}

      <button onClick={submit} disabled={uploading || !file}
        style={{ padding: '10px 24px', background: 'var(--accent)', color: '#0e0f0d', fontWeight: 600, borderRadius: 6, fontSize: 14, opacity: uploading || !file ? 0.5 : 1, cursor: uploading || !file ? 'not-allowed' : 'pointer' }}>
        {uploading ? 'Processing…' : 'Ingest file'}
      </button>

      {result && (
        <div style={{ marginTop: 24, padding: '18px 20px', background: 'rgba(124,252,110,0.06)', border: '1px solid rgba(124,252,110,0.2)', borderRadius: 8 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 10 }}>
            <CheckCircle size={16} color="var(--accent)" />
            <span style={{ fontWeight: 500 }}>Ingestion complete</span>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3,1fr)', gap: 12 }}>
            {[['Total rows', result.total], ['Records created', result.created], ['Failed rows', result.failed]].map(([l, v]) => (
              <div key={l}>
                <div style={{ fontSize: 11, color: 'var(--text3)', marginBottom: 2 }}>{l}</div>
                <div style={{ fontSize: 20, fontWeight: 600, fontFamily: 'var(--mono)', color: l === 'Failed rows' && v > 0 ? 'var(--warn)' : 'var(--text)' }}>{v}</div>
              </div>
            ))}
          </div>
          <div style={{ marginTop: 12, fontSize: 12, color: 'var(--text2)' }}>
            Batch ID: <span style={{ fontFamily: 'var(--mono)', color: 'var(--text3)' }}>{result.batch_id}</span>
            &nbsp;·&nbsp; Records are now visible in the <a href="/review">Review Queue</a>
          </div>
        </div>
      )}
    </div>
  )
}
