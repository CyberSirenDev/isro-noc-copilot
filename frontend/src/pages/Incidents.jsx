import React, { useState, useEffect } from 'react'
import { History, Clock, AlertTriangle, CheckCircle, TrendingDown, Plus, X } from 'lucide-react'

function SeverityDot({ severity }) {
  const colors = { CRITICAL: 'var(--severity-critical)', HIGH: 'var(--severity-high)', MEDIUM: 'var(--severity-medium)', LOW: 'var(--severity-low)' }
  return <div style={{ width: 8, height: 8, borderRadius: '50%', background: colors[severity] || 'var(--text-muted)', flexShrink: 0, boxShadow: `0 0 5px ${colors[severity] || 'transparent'}` }} />
}

function IncidentDetail({ inc }) {
  if (!inc) return (
    <div style={{ height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', flexDirection: 'column', gap: 12, color: 'var(--text-muted)' }}>
      <History size={32} />
      <div style={{ fontSize: 13 }}>Select an incident to view details</div>
    </div>
  )
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 6 }}>
          <span className={`badge badge-${(inc.severity||'low').toLowerCase()}`}>{inc.severity}</span>
          <span className="badge badge-low" style={{ fontSize: 9 }}>{inc.status?.toUpperCase()}</span>
          <span style={{ fontSize: 10, color: 'var(--text-muted)', marginLeft: 'auto', fontFamily: 'var(--font-mono)' }}>{inc.id}</span>
        </div>
        <div style={{ fontSize: 14, fontWeight: 700, lineHeight: 1.4, color: 'var(--text-primary)' }}>{inc.title}</div>
        <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4 }}>
          {new Date(inc.date).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })}
        </div>
      </div>

      {/* Key Metrics */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3,1fr)', gap: 8 }}>
        {[
          { label: 'Duration', value: `${inc.duration_min}m`, color: 'var(--accent-orange)' },
          { label: 'Prediction Lead', value: `${inc.lead_time_min}m`, color: 'var(--accent-green)' },
          { label: 'ML Confidence', value: `${Math.round(inc.prediction_accuracy * 100)}%`, color: 'var(--accent-blue)' },
        ].map(({ label, value, color }) => (
          <div key={label} style={{ padding: '10px 12px', background: 'rgba(255,255,255,0.02)', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border)', textAlign: 'center' }}>
            <div style={{ fontSize: 16, fontWeight: 800, color }}>{value}</div>
            <div style={{ fontSize: 10, color: 'var(--text-muted)', marginTop: 2 }}>{label}</div>
          </div>
        ))}
      </div>

      <div>
        <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 6 }}>Root Cause</div>
        <div style={{ fontSize: 12, color: 'var(--text-secondary)', lineHeight: 1.6, padding: '10px 12px', background: 'rgba(255,255,255,0.02)', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border)' }}>
          {inc.root_cause}
        </div>
      </div>

      <div>
        <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 6 }}>Resolution</div>
        <div style={{ fontSize: 12, color: 'var(--text-secondary)', lineHeight: 1.6, padding: '10px 12px', background: 'rgba(34,197,94,0.04)', borderRadius: 'var(--radius-sm)', border: '1px solid rgba(34,197,94,0.15)' }}>
          {inc.resolution}
        </div>
      </div>

      <div>
        <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 6 }}>Affected</div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5 }}>
          {inc.affected_devices?.map((d, i) => (
            <span key={i} style={{ fontFamily: 'var(--font-mono)', fontSize: 10, padding: '2px 7px', background: 'rgba(6,182,212,0.08)', border: '1px solid rgba(6,182,212,0.2)', borderRadius: 4, color: 'var(--accent-cyan)' }}>{d}</span>
          ))}
          {inc.affected_services?.map((s, i) => (
            <span key={i} className="badge badge-medium" style={{ fontSize: 9 }}>{s}</span>
          ))}
        </div>
      </div>

      <div style={{ padding: '10px 14px', background: 'rgba(34,197,94,0.06)', border: '1px solid rgba(34,197,94,0.15)', borderRadius: 'var(--radius-sm)', display: 'flex', gap: 10, alignItems: 'center' }}>
        <TrendingDown size={14} color="var(--accent-green)" />
        <div>
          <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--accent-green)' }}>
            {inc.time_saved_min} minutes of downtime prevented
          </div>
          <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
            Predictive detection gave operators {inc.lead_time_min}m lead time before impact
          </div>
        </div>
      </div>
    </div>
  )
}

function IngestModal({ onClose, onIngest }) {
  const [form, setForm] = useState({ id: `INC-${Date.now().toString().slice(-4)}`, title: '', fault_type: '', root_cause: '', resolution: '', time_saved: '' })

  return (
    <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.7)', backdropFilter: 'blur(4px)', zIndex: 999, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 20 }}>
      <div className="card" style={{ width: '100%', maxWidth: 520, maxHeight: '90vh', overflow: 'auto' }}>
        <div className="card-header">
          <span className="card-title"><Plus size={13} /> Ingest New Incident</span>
          <button className="btn btn-ghost btn-sm" onClick={onClose}><X size={13} /></button>
        </div>
        <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {[
            { key: 'id', label: 'Incident ID' },
            { key: 'title', label: 'Title' },
            { key: 'fault_type', label: 'Fault Type (e.g. BGP_ROUTE_FLAP)' },
            { key: 'root_cause', label: 'Root Cause' },
            { key: 'resolution', label: 'Resolution' },
            { key: 'time_saved', label: 'Time Saved (e.g. 15 minutes)' },
          ].map(({ key, label }) => (
            <div key={key}>
              <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 5 }}>{label}</div>
              <input className="input" value={form[key]} onChange={e => setForm(f => ({ ...f, [key]: e.target.value }))} />
            </div>
          ))}
          <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', marginTop: 4 }}>
            <button className="btn btn-outline btn-sm" onClick={onClose}>Cancel</button>
            <button className="btn btn-primary btn-sm" onClick={() => { onIngest(form); onClose() }}>Ingest to Knowledge Base</button>
          </div>
        </div>
      </div>
    </div>
  )
}

export default function Incidents() {
  const [incidents, setIncidents] = useState([])
  const [selected, setSelected] = useState(null)
  const [showIngest, setShowIngest] = useState(false)
  
  const fetchIncidents = () => {
    fetch('/api/incidents')
      .then(res => res.json())
      .then(data => {
        if (data.incidents) setIncidents(data.incidents)
      })
      .catch(console.error)
  }

  useEffect(() => {
    fetchIncidents()
  }, [])

  const handleIngest = async (form) => {
    try {
      await fetch('/api/incidents/ingest', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(form)
      })
      fetchIncidents() // refresh list
    } catch (err) {
      console.error("Failed to ingest", err)
    }
  }


  return (
    <div style={{ display: 'flex', gap: 16, height: 'calc(100vh - 100px)' }}>
      {/* Left: List */}
      <div className="card" style={{ flex: 1, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
        <div className="card-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <span className="card-title"><History size={13} /> Historical Incidents & Autopsies</span>
            <span style={{ fontSize: 11, color: 'var(--text-muted)', marginLeft: 8 }}>{incidents.length} records</span>
          </div>
          <button className="btn btn-primary btn-sm" onClick={() => setShowIngest(true)}>
            <Plus size={11} /> Ingest
          </button>
        </div>
        <div style={{ flex: 1, overflowY: 'auto' }}>
          {incidents.map((inc, i) => {
            const isSelected = selected?.id === inc.id
            return (
              <div key={inc.id} style={{
                padding: '12px 16px',
                borderBottom: '1px solid var(--border)',
                background: isSelected ? 'var(--bg-card-hover)' : 'transparent',
                cursor: 'pointer',
                transition: 'background 0.2s',
              }} onClick={() => setSelected(inc)}>
                <div style={{ display: 'flex', gap: 10, alignItems: 'center', marginBottom: 6 }}>
                  <SeverityDot severity={inc.severity} />
                  <span style={{ fontSize: 13, fontWeight: 700, color: 'var(--text-primary)' }}>{inc.title}</span>
                  <span style={{ marginLeft: 'auto', fontSize: 11, color: 'var(--text-muted)' }}>
                    {new Date(inc.date).toLocaleDateString()}
                  </span>
                </div>
                <div style={{ display: 'flex', gap: 12, fontSize: 11, color: 'var(--text-muted)' }}>
                  <span style={{ fontFamily: 'var(--font-mono)' }}>{inc.id}</span>
                  <span>{inc.fault_type}</span>
                  <span style={{ color: 'var(--accent-cyan)' }}>{inc.duration_min}m duration</span>
                </div>
              </div>
            )
          })}
        </div>
      </div>
      
      {/* Right: Detail */}
      <div style={{ width: 450, overflowY: 'auto' }}>
        <div className="card" style={{ height: '100%' }}>
          <IncidentDetail inc={selected} />
        </div>
      </div>
      {showIngest && <IngestModal onClose={() => setShowIngest(false)} onIngest={handleIngest} />}
    </div>
  )
}