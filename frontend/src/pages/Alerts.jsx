import React, { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { AlertTriangle, Clock, Filter, CheckCircle, Loader2, Activity } from 'lucide-react'
import { useApp } from '../App.jsx'

function AlertDetail({ alert, onExplain }) {
  const [healingState, setHealingState] = useState('idle');
  const [healingResult, setHealingResult] = useState(null);

  useEffect(() => {
    setHealingState('idle');
    setHealingResult(null);
  }, [alert?.device_id, alert?.fault_type]);

  if (!alert) return null
  const sevClass = `badge-${(alert.severity||'low').toLowerCase()}`
  const sevColor = {
    CRITICAL: 'var(--severity-critical)', HIGH: 'var(--severity-high)',
    MEDIUM: 'var(--severity-medium)', LOW: 'var(--severity-low)'
  }[alert.severity] || 'var(--accent-blue)'

  return (
    <div className="card" style={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
      <div className="card-header" style={{ flexShrink: 0 }}>
        <span className="card-title"><AlertTriangle size={13} /> Alert Detail</span>
        <span className={`badge ${sevClass}`}>{alert.severity}</span>
      </div>
      <div className="card-body" style={{ display:'flex', flexDirection:'column', gap: 14, overflowY: 'auto', flex: 1 }}>
        <div>
          <div className="text-xs text-muted mb-2">FAULT TYPE</div>
          <div style={{ fontSize: 15, fontWeight: 700, color: sevColor }}>
            {alert.fault_type?.replace(/_/g,' ')}
          </div>
        </div>
        <div>
          <div className="text-xs text-muted mb-2">DEVICE</div>
          <div className="font-mono text-accent-cyan" style={{ fontSize: 13 }}>{alert.device_id}</div>
        </div>
        <div>
          <div className="text-xs text-muted mb-2">CONFIDENCE</div>
          <div style={{ display:'flex', flexDirection:'column', gap: 4 }}>
            <div style={{ fontSize: 22, fontWeight: 800, color: sevColor }}>
              {Math.round((alert.confidence||0)*100)}%
            </div>
            <div className="conf-bar">
              <div className="conf-bar-fill" style={{ width:`${(alert.confidence||0)*100}%`, background: sevColor }} />
            </div>
          </div>
        </div>
        {alert.tti_minutes && (
          <div style={{ padding:'10px 14px', background:'rgba(245,158,11,0.08)', border:'1px solid rgba(245,158,11,0.2)', borderRadius:'var(--radius)' }}>
            <div className="text-xs text-muted mb-1">TIME TO IMPACT</div>
            <div style={{ display:'flex', alignItems:'center', gap: 6 }}>
              <Clock size={14} color="var(--accent-yellow)" />
              <span style={{ fontSize: 18, fontWeight: 800, color:'var(--accent-yellow)' }}>{alert.tti_minutes} min</span>
            </div>
          </div>
        )}
        <div>
          <div className="text-xs text-muted mb-2">AFFECTED DEVICES</div>
          <div style={{ display:'flex', gap: 5, flexWrap:'wrap' }}>
            {(alert.affected_devices||[]).map((d, i) => (
              <span key={i} style={{ padding:'2px 8px', background:'rgba(6,182,212,0.1)', border:'1px solid rgba(6,182,212,0.2)', borderRadius:20, fontSize:11, fontFamily:'var(--font-mono)', color:'var(--accent-cyan)' }}>{d}</span>
            ))}
          </div>
        </div>
        <div>
          <div className="text-xs text-muted mb-2">CONTRIBUTING SIGNALS</div>
          <div style={{ display:'flex', flexDirection:'column', gap: 3 }}>
            {(alert.contributing_signals||[]).map((s, i) => (
              <div key={i} style={{ fontSize: 11, padding:'3px 8px', background:'var(--bg-base)', borderRadius:'var(--radius-sm)', fontFamily:'var(--font-mono)', color:'var(--text-secondary)' }}>
                {s}
              </div>
            ))}
          </div>
        </div>
        <div>
          <div className="text-xs text-muted mb-2">SERVICES AT RISK</div>
          <div style={{ display:'flex', gap: 5, flexWrap:'wrap' }}>
            {(alert.affected_services||[]).map((s, i) => (
              <span key={i} className="badge badge-medium">{s}</span>
            ))}
          </div>
        </div>

        {alert.exact_counts && (
          <div style={{ padding:'10px 14px', background:'rgba(59,130,246,0.08)', border:'1px solid rgba(59,130,246,0.2)', borderRadius:'var(--radius)' }}>
            <div className="text-xs text-muted mb-1" style={{color: 'var(--accent-blue)', fontWeight: 700}}>REAL-TIME CORRELATION & EXACT COUNTS</div>
            <div style={{ display:'flex', flexDirection:'column', gap: 6, marginTop: 8 }}>
              <div style={{ display:'flex', justifyContent:'space-between', fontSize: 13 }}>
                <span className="text-muted">Impacted Users:</span>
                <span style={{ fontWeight: 800, color:'var(--text-primary)' }}>{alert.exact_counts.impacted_users}</span>
              </div>
              <div style={{ display:'flex', justifyContent:'space-between', fontSize: 13 }}>
                <span className="text-muted">Affected Services:</span>
                <span style={{ fontWeight: 800, color:'var(--text-primary)' }}>{alert.exact_counts.affected_services_count}</span>
              </div>
              <div style={{ display:'flex', justifyContent:'space-between', fontSize: 13 }}>
                <span className="text-muted">Affected Devices:</span>
                <span style={{ fontWeight: 800, color:'var(--text-primary)' }}>{alert.exact_counts.affected_devices_count}</span>
              </div>
              {alert.correlated_context && alert.correlated_context["Config Drift"] && (
                <div style={{ display:'flex', justifyContent:'space-between', fontSize: 13 }}>
                  <span className="text-muted">Config Drift:</span>
                  <span style={{ fontWeight: 800, color: alert.correlated_context["Config Drift"] === "None" ? 'var(--accent-green)' : 'var(--severity-critical)' }}>
                    {alert.correlated_context["Config Drift"]}
                  </span>
                </div>
              )}
            </div>
          </div>
        )}

        {alert.evidence_chain && alert.evidence_chain.length > 0 && (
          <div style={{ padding:'10px 14px', background:'rgba(16,185,129,0.08)', border:'1px solid rgba(16,185,129,0.2)', borderRadius:'var(--radius)' }}>
            <div className="text-xs text-muted mb-1" style={{color: 'var(--accent-green)'}}>EXPLAINABLE AI - EVIDENCE CHAIN</div>
            <div style={{ display:'flex', flexDirection:'column', gap: 4 }}>
              {alert.evidence_chain.map((e, i) => (
                <div key={i} style={{ fontSize: 11, fontFamily:'var(--font-mono)', color:'var(--text-primary)' }}>{e}</div>
              ))}
            </div>
            {alert.historical_similarity && (
              <div style={{ marginTop: 8, fontSize: 11, color:'var(--accent-green)', fontWeight: 600 }}>
                💡 {alert.historical_similarity}
              </div>
            )}
          </div>
        )}

        <button className="btn btn-primary w-full" onClick={() => onExplain(alert)}>
          🤖 Get Copilot Analysis
        </button>

        {alert.fault_type !== "NORMAL" && healingState === 'idle' && (
          <button className="btn w-full" style={{background: 'var(--severity-critical)', color: '#fff'}} onClick={() => setHealingState('confirming')}>
            ⚡ Execute Self-Healing
          </button>
        )}

        {healingState === 'confirming' && (
          <div style={{ padding: '16px', background: 'rgba(239,68,68,0.05)', border: '1px solid rgba(239,68,68,0.2)', borderRadius: 'var(--radius)' }}>
            <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--text-primary)', marginBottom: 8, textAlign: 'center' }}>
              Are you sure you want to execute self-healing on <span style={{ color: 'var(--severity-critical)' }}>{alert.device_id}</span>?
            </div>
            <div style={{ display: 'flex', gap: 10, marginTop: 12 }}>
              <button className="btn w-full" style={{ background: 'var(--bg-card-hover)', color: 'var(--text-primary)' }} onClick={() => setHealingState('idle')}>
                Cancel
              </button>
              <button className="btn w-full" style={{ background: 'var(--severity-critical)', color: '#fff' }} onClick={async () => {
                 setHealingState('loading');
                 try {
                     const res = await fetch('/api/actions/execute', {
                        method: 'POST', headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({action: 'auto-remediate', target: alert.device_id})
                     });
                     const data = await res.json();
                     setHealingResult(data);
                     setHealingState('success');
                 } catch (err) {
                     setHealingState('error');
                 }
              }}>
                Continue
              </button>
            </div>
          </div>
        )}

        {healingState === 'loading' && (
          <div style={{ padding: '16px', background: 'rgba(255,255,255,0.02)', border: '1px dashed var(--border)', borderRadius: 'var(--radius)', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 12 }}>
             <Loader2 size={24} color="var(--accent-blue)" className="spinner" style={{ animation: 'spin 1s linear infinite' }} />
             <span style={{ fontSize: 13, color: 'var(--text-muted)' }}>Executing configuration changes on {alert.device_id}...</span>
          </div>
        )}

        {healingState === 'success' && healingResult && (
          <div style={{ padding: '16px', background: 'rgba(16,185,129,0.05)', border: '1px solid rgba(16,185,129,0.3)', borderRadius: 'var(--radius)', position: 'relative', overflow: 'hidden' }}>
             <div style={{ position: 'absolute', top: 0, left: 0, right: 0, height: 2, background: 'var(--accent-green)' }} />
             <div style={{ display: 'flex', gap: 10, alignItems: 'center', marginBottom: 12 }}>
               <CheckCircle size={18} color="var(--accent-green)" />
               <span style={{ fontSize: 13, fontWeight: 700, color: 'var(--accent-green)' }}>Self-Healing Successful</span>
             </div>
             <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
               <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12 }}>
                 <span className="text-muted">Action:</span>
                 <span style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-primary)' }}>{healingResult.action}</span>
               </div>
               <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12 }}>
                 <span className="text-muted">Latency Improved:</span>
                 <span style={{ color: 'var(--accent-blue)', fontWeight: 600 }}><Activity size={10} style={{display:'inline'}} /> {healingResult.metrics_improved.latency}</span>
               </div>
               <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12 }}>
                 <span className="text-muted">Packet Loss:</span>
                 <span style={{ color: 'var(--accent-green)', fontWeight: 600 }}>{healingResult.metrics_improved.packet_loss}</span>
               </div>
             </div>
          </div>
        )}

        {healingState === 'error' && (
          <div style={{ padding: '12px', background: 'rgba(239,68,68,0.1)', color: 'var(--severity-critical)', fontSize: 12, borderRadius: 'var(--radius)', textAlign: 'center' }}>
            Failed to execute self-healing. Check connection to air-gapped controller.
          </div>
        )}
      </div>
    </div>
  )
}

export default function Alerts() {
  const { alerts } = useApp()
  const [selected, setSelected] = useState(null)
  const [filter, setFilter]     = useState('ALL')

  const filtered = alerts.filter(a => filter === 'ALL' || a.severity === filter)

  const counts = {
    CRITICAL: alerts.filter(a => a.severity === 'CRITICAL').length,
    HIGH:     alerts.filter(a => a.severity === 'HIGH').length,
    MEDIUM:   alerts.filter(a => a.severity === 'MEDIUM').length,
    LOW:      alerts.filter(a => a.severity === 'LOW').length,
  }

  const navigate = useNavigate()

  const goToCopilot = (alert) => {
    localStorage.setItem('pending_explain_alert', JSON.stringify(alert))
    navigate('/copilot')
  }

  const groupedAlerts = filtered.reduce((groups, alert) => {
    const dtStr = alert.formatted_datetime || '';
    let dateStr = 'Unknown Date';
    if (dtStr) {
      const parts = dtStr.split(' ');
      const d = new Date(parts[0]);
      if (!isNaN(d.getTime())) {
        dateStr = d.toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' });
      } else {
        dateStr = parts[0];
      }
    }
    if (!groups[dateStr]) groups[dateStr] = [];
    groups[dateStr].push(alert);
    return groups;
  }, {});

  return (
    <div style={{ display:'flex', gap: 16, height:'calc(100vh - 100px)' }}>
      {/* Left: Alert List */}
      <div style={{ flex: 1, display:'flex', flexDirection:'column', gap: 12 }}>
        {/* Filter row */}
        <div style={{ display:'flex', gap: 8, alignItems:'center' }}>
          <Filter size={13} color="var(--text-muted)" />
          <div className="tabs">
            {['ALL','CRITICAL','HIGH','MEDIUM','LOW'].map(f => (
              <div key={f} className={`tab ${filter===f?'active':''}`} onClick={() => setFilter(f)}>
                {f} {counts[f] !== undefined && counts[f] > 0 ? `(${counts[f]})` : ''}
              </div>
            ))}
          </div>
          <span style={{ marginLeft:'auto', fontSize: 11, color:'var(--text-muted)' }}>
            {filtered.length} alerts · Auto-refresh 20s
          </span>
        </div>

        <div className="card" style={{ flex: 1, overflow:'hidden', display:'flex', flexDirection:'column' }}>
          <div className="card-header">
            <span className="card-title"><AlertTriangle size={13} /> Predictive Alert Feed</span>
            <span style={{ fontSize: 11, color:'var(--text-muted)' }}>Ranked by confidence</span>
          </div>
          <div style={{ flex: 1, overflowY:'auto' }}>
            {filtered.length === 0 ? (
              <div style={{ padding: 40, textAlign:'center', color:'var(--text-muted)', fontSize: 13 }}>
                ✅ No active alerts in the selected category
              </div>
            ) : Object.keys(groupedAlerts).map(dateStr => (
              <div key={dateStr}>
                <div style={{ padding: '8px 12px', background: 'var(--bg-card-hover)', fontSize: 12, fontWeight: 700, color: 'var(--text-primary)', position: 'sticky', top: 0, zIndex: 10, borderBottom: '1px solid var(--border-color)' }}>
                  {dateStr}
                </div>
                {groupedAlerts[dateStr].map((a) => {
                  const i = filtered.indexOf(a);
                  const sevColor = { CRITICAL:'var(--severity-critical)', HIGH:'var(--severity-high)', MEDIUM:'var(--severity-medium)', LOW:'var(--severity-low)' }[a.severity] || 'var(--accent-blue)';
                  const exactTime = a.formatted_datetime ? a.formatted_datetime.split(' ')[1] : '';
                  return (
                    <div key={i} className="alert-item"
                      style={{ '--sev-color': sevColor, background: selected === i ? 'var(--bg-card-hover)' : '' }}
                      onClick={() => setSelected(selected === i ? null : i)}>
                      <div className="alert-header">
                        <span className="alert-title">{a.fault_type?.replace(/_/g,' ')}</span>
                        <span className={`badge badge-${(a.severity||'low').toLowerCase()}`}>{a.severity}</span>
                      </div>
                      <div style={{ display:'flex', gap: 10, alignItems:'center', flexWrap:'wrap' }}>
                        <span className="alert-device">{a.device_id}</span>
                        {exactTime && (
                          <span style={{ fontSize: 10, color: 'var(--text-muted)' }}><Clock size={9} style={{display:'inline', marginBottom:2}} /> {exactTime}</span>
                        )}
                        {a.tti_minutes && (
                          <span className="alert-tti"><Clock size={9} /> {a.tti_minutes}m to impact</span>
                        )}
                        <span style={{ marginLeft:'auto', fontSize: 11, fontWeight: 700, color: sevColor }}>
                          {Math.round((a.confidence||0)*100)}% confidence
                        </span>
                      </div>
                      <div className="conf-bar">
                        <div className="conf-bar-fill" style={{ width:`${(a.confidence||0)*100}%`, background: sevColor }} />
                      </div>
                      {a.contributing_signals?.length > 0 && (
                        <div style={{ fontSize: 10, color:'var(--text-muted)', fontFamily:'var(--font-mono)', marginTop: 2 }}>
                          {a.contributing_signals.slice(0,2).join(' · ')}
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Right: Detail */}
      <div style={{ width: 300 }}>
        {selected !== null && filtered[selected] ? (
          <AlertDetail alert={filtered[selected]} onExplain={goToCopilot} />
        ) : (
          <div className="card" style={{ height:'100%', display:'flex', alignItems:'center', justifyContent:'center', flexDirection:'column', gap: 10 }}>
            <AlertTriangle size={32} color="var(--text-muted)" />
            <div style={{ fontSize: 13, color:'var(--text-muted)', textAlign:'center' }}>
              Select an alert<br/>to view details
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
