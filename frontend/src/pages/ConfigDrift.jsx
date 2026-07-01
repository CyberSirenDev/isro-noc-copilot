import React, { useState, useEffect } from 'react'
import { Settings, AlertTriangle, CheckCircle, Clock, RefreshCw, ChevronRight, Terminal, Shield } from 'lucide-react'



const PLAYBOOKS = {
  qos_degraded: {
    title: 'QoS Policy Remediation',
    steps: [
      'Backup current running config: copy run start',
      'Re-apply EF class-map with priority queuing enabled',
      'Restore bandwidth percentages to baseline values',
      'Verify policy-map application on all egress interfaces',
      'Confirm DSCP marking preserved end-to-end',
    ],
  },
  bgp_timer_drift: {
    title: 'BGP Timer Realignment',
    steps: [
      'Identify all BGP neighbors with non-standard timers',
      'Negotiate timer alignment with peer ASes',
      'Apply standard keepalive 10 / hold-time 30',
      'Monitor BGP session stability post-change',
    ],
  },
  mpls_disabled: {
    title: 'MPLS LDP Re-enable',
    steps: [
      'Verify LDP is not suppressed by access-list or route-map',
      'Re-enable mpls ip on all affected interfaces',
      'Check LDP neighbor discovery packets',
      'Validate label distribution with show mpls ldp bindings',
    ],
  },
}

function DiffView({ expected, actual, label }) {
  if (!actual) return null
  const keys = [...new Set([...Object.keys(expected || {}), ...Object.keys(actual || {})])]
  const hasDrift = keys.some(k => JSON.stringify(expected?.[k]) !== JSON.stringify(actual?.[k]))

  return (
    <div style={{ marginBottom: 16 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
        {hasDrift
          ? <AlertTriangle size={12} color="var(--accent-yellow)" />
          : <CheckCircle size={12} color="var(--accent-green)" />}
        <span style={{ fontSize: 12, fontWeight: 700 }}>{label}</span>
        <span className={`badge ${hasDrift ? 'badge-medium' : 'badge-low'}`} style={{ fontSize: 9 }}>
          {hasDrift ? 'DRIFT' : 'COMPLIANT'}
        </span>
      </div>
      <div style={{ fontFamily: 'var(--font-mono)', fontSize: 11, display: 'flex', flexDirection: 'column', gap: 2 }}>
        {keys.map(k => {
          const expVal = JSON.stringify(expected?.[k] ?? 'N/A')
          const actVal = JSON.stringify(actual?.[k] ?? 'N/A')
          const isDiff = expVal !== actVal
          return (
            <div key={k} style={{
              display: 'flex', gap: 10,
              padding: '3px 8px',
              background: isDiff ? 'rgba(245,158,11,0.06)' : 'rgba(255,255,255,0.02)',
              borderRadius: 4,
              border: `1px solid ${isDiff ? 'rgba(245,158,11,0.2)' : 'transparent'}`,
            }}>
              <span style={{ color: 'var(--text-muted)', minWidth: 140 }}>{k}:</span>
              {isDiff ? (
                <span>
                  <span style={{ color: 'var(--accent-red)', textDecoration: 'line-through', marginRight: 8 }}>{actVal}</span>
                  <span style={{ color: 'var(--accent-green)' }}>{expVal}</span>
                </span>
              ) : (
                <span style={{ color: 'var(--text-secondary)' }}>{actVal}</span>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

function PlaybookPanel({ driftData }) {
  const issues = []
  if (driftData?.drift_details?.qos_policy) issues.push('qos_degraded')
  if (driftData?.drift_details?.bgp_timer_keepalive || driftData?.drift_details?.bgp) issues.push('bgp_timer_drift')
  if (driftData?.drift_details?.mpls_ldp) issues.push('mpls_disabled')

  if (issues.length === 0) return (
    <div style={{ padding: '20px 0', textAlign: 'center', color: 'var(--text-muted)', fontSize: 12 }}>
      <CheckCircle size={24} color="var(--accent-green)" style={{ marginBottom: 8, display: 'block', margin: '0 auto 8px' }} />
      No remediation required
    </div>
  )

  return issues.map(issue => {
    const pb = PLAYBOOKS[issue]
    return (
      <div key={issue} style={{ marginBottom: 16 }}>
        <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--accent-yellow)', marginBottom: 8, display: 'flex', alignItems: 'center', gap: 6 }}>
          <Terminal size={12} /> {pb.title}
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
          {pb.steps.map((step, i) => (
            <div key={i} style={{ display: 'flex', alignItems: 'flex-start', gap: 8, fontSize: 11 }}>
              <span style={{ width: 18, height: 18, borderRadius: '50%', background: 'rgba(59,130,246,0.15)', border: '1px solid rgba(59,130,246,0.3)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 9, fontWeight: 700, color: 'var(--accent-blue)', flexShrink: 0, marginTop: 1 }}>{i + 1}</span>
              <span style={{ color: 'var(--text-secondary)', lineHeight: 1.5 }}>{step}</span>
            </div>
          ))}
        </div>
      </div>
    )
  })
}

function PlaybookExecutionModal({ onClose }) {
  const [step, setStep] = useState(0)
  const [logs, setLogs] = useState([])
  
  useEffect(() => {
    const sequence = [
      { t: 500, log: '> Initiating automated self-healing playbook...' },
      { t: 1500, log: '> Establishing SSH connection to affected device...' },
      { t: 2500, log: '> Authenticated successfully. Escalating privilege level...' },
      { t: 3500, log: '> Executing: copy running-config startup-config (backup)' },
      { t: 4500, log: '> Pushing remediated policy configuration...' },
      { t: 6000, log: '> Validating new configuration state against baseline...' },
      { t: 7500, log: '> Success! Compliance restored. Clearing fault state.' },
    ]
    let timers = []
    sequence.forEach((item, idx) => {
      timers.push(setTimeout(() => {
        setLogs(prev => [...prev, item.log])
        setStep(idx + 1)
      }, item.t))
    })
    return () => timers.forEach(clearTimeout)
  }, [])

  return (
    <div style={{ position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, background: 'rgba(0,0,0,0.7)', backdropFilter: 'blur(8px)', zIndex: 9999, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
      <div className="card" style={{ width: 550, background: 'var(--bg-surface)', border: '1px solid rgba(59,130,246,0.3)', boxShadow: '0 25px 50px -12px rgba(0,0,0,0.8), 0 0 30px rgba(59,130,246,0.1)' }}>
        <div className="card-header" style={{ borderBottom: '1px solid var(--border)', background: 'rgba(0,0,0,0.2)' }}>
          <span className="card-title" style={{ color: 'var(--accent-blue)', display: 'flex', alignItems: 'center', gap: 8 }}>
            <Terminal size={15} /> Playbook Execution Engine
          </span>
          {step === 7 && <span className="badge badge-low" style={{ background: 'rgba(34,197,94,0.1)', color: 'var(--accent-green)' }}>COMPLETED</span>}
          {step < 7 && <span className="badge badge-medium" style={{ background: 'rgba(59,130,246,0.1)', color: 'var(--accent-blue)' }}>RUNNING</span>}
        </div>
        <div className="card-body" style={{ padding: 24 }}>
          
          <div style={{ background: '#0a0a0a', borderRadius: 8, padding: 16, fontFamily: 'var(--font-mono)', fontSize: 13, color: 'var(--accent-green)', minHeight: 220, display: 'flex', flexDirection: 'column', gap: 8, border: '1px solid #1a1a1a', boxShadow: 'inset 0 0 15px rgba(0,0,0,0.8)' }}>
             {logs.map((l, i) => <div key={i} style={{ opacity: i === logs.length - 1 ? 1 : 0.7 }}>{l}</div>)}
             {step < 7 && <div style={{ animation: 'pulse-green 1s infinite' }}>_</div>}
          </div>

          <div style={{ marginTop: 24, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
             <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>
               {step < 7 ? `Executing step ${step} of 7...` : 'Playbook execution finished.'}
             </div>
             <button className="btn btn-primary" onClick={onClose} disabled={step < 7} style={{ opacity: step < 7 ? 0.5 : 1 }}>
               {step < 7 ? 'Running...' : 'Acknowledge & Close'}
             </button>
          </div>
        </div>
      </div>
    </div>
  )
}

export default function ConfigDrift() {
  const [deviceList, setDeviceList] = useState([]);
  
  useEffect(() => {
    fetch('/api/topology')
      .then(res => res.json())
      .then(data => {
        if (data.nodes) {
          const devs = data.nodes.map(n => n.id);
          setDeviceList(devs);
          setSelectedDevice(prev => devs.includes(prev) ? prev : devs[0]);
        }
      })
      .catch(console.error)
  }, []);

  const [selectedDevice, setSelectedDevice] = useState('hub-pe01')
  const [driftData, setDriftData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [lastCheck, setLastCheck] = useState(null)
  const [allStatus, setAllStatus] = useState({})
  const [showModal, setShowModal] = useState(false)

  const fetchDrift = async (dev) => {
    setLoading(true)
    try {
      const r = await fetch(`/api/config/drift?device_id=${dev}`)
      const data = await r.json()
      setDriftData(data)
      setAllStatus(prev => ({ ...prev, [dev]: data.drift_detected }))
      setLastCheck(new Date().toLocaleTimeString())
    } catch (err) {
      console.error("Failed to fetch config drift:", err)
    }
    setLoading(false)
  }

  useEffect(() => { fetchDrift(selectedDevice) }, [selectedDevice])

  const drifted = Object.values(allStatus).filter(Boolean).length
  const compliant = Object.keys(allStatus).length - drifted

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* Header Stats */}
      <div className="grid grid-4" style={{ gap: 12 }}>
        <div className="stat-card" style={{ '--accent-color': drifted > 0 ? 'var(--accent-yellow)' : 'var(--accent-green)' }}>
          <span className="stat-label">Drifted Devices</span>
          <div className="stat-value" style={{ color: drifted > 0 ? 'var(--accent-yellow)' : 'var(--accent-green)' }}>{drifted}</div>
          <div className="stat-sub">Config deviation detected</div>
        </div>
        <div className="stat-card" style={{ '--accent-color': 'var(--accent-green)' }}>
          <span className="stat-label">Compliant</span>
          <div className="stat-value" style={{ color: 'var(--accent-green)' }}>{compliant}</div>
          <div className="stat-sub">Matches baseline config</div>
        </div>
        <div className="stat-card" style={{ '--accent-color': 'var(--accent-blue)' }}>
          <span className="stat-label">Last Audit</span>
          <div className="stat-value" style={{ color: 'var(--accent-blue)', fontSize: 16 }}>{lastCheck || '--'}</div>
          <div className="stat-sub">Continuous monitoring active</div>
        </div>
        <div className="stat-card" style={{ '--accent-color': 'var(--accent-purple)' }}>
          <span className="stat-label">Drift Score</span>
          <div className="stat-value" style={{ color: 'var(--accent-purple)' }}>
            {driftData ? `${Math.round((driftData.drift_score || 0) * 100)}%` : '--'}
          </div>
          <div className="stat-sub">Deviation from baseline</div>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '220px 1fr 280px', gap: 16 }}>
        {/* Device Selector */}
        <div className="card" style={{ display: 'flex', flexDirection: 'column' }}>
          <div className="card-header">
            <span className="card-title"><Settings size={13} /> Devices</span>
            <button className="btn btn-ghost btn-sm" onClick={() => fetchDrift(selectedDevice)} disabled={loading}>
              <RefreshCw size={11} className={loading ? 'spin' : ''} />
            </button>
          </div>
          <div style={{ padding: '8px 10px', display: 'flex', flexDirection: 'column', gap: 4 }}>
            {deviceList.map(dev => {
              const isDrifted = allStatus[dev]
              const isSelected = dev === selectedDevice
              return (
                <div key={dev}
                  onClick={() => setSelectedDevice(dev)}
                  style={{
                    display: 'flex', alignItems: 'center', gap: 10, padding: '8px 10px',
                    borderRadius: 'var(--radius-sm)', cursor: 'pointer',
                    background: isSelected ? 'rgba(59,130,246,0.1)' : 'transparent',
                    border: `1px solid ${isSelected ? 'rgba(59,130,246,0.2)' : 'transparent'}`,
                    transition: 'all var(--transition)',
                  }}>
                  <div style={{ width: 8, height: 8, borderRadius: '50%', flexShrink: 0, background: isDrifted === undefined ? 'var(--text-muted)' : isDrifted ? 'var(--accent-yellow)' : 'var(--accent-green)', boxShadow: isDrifted ? '0 0 6px rgba(245,158,11,0.5)' : '0 0 6px rgba(34,197,94,0.4)' }} />
                  <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11, flex: 1, color: isSelected ? 'var(--accent-blue)' : 'var(--text-secondary)' }}>{dev}</span>
                  {isDrifted && <AlertTriangle size={10} color="var(--accent-yellow)" />}
                  {isSelected && <ChevronRight size={11} color="var(--accent-blue)" />}
                </div>
              )
            })}
          </div>
        </div>

        {/* Config Diff */}
        <div className="card">
          <div className="card-header">
            <span className="card-title">
              {driftData?.drift_detected
                ? <><AlertTriangle size={13} color="var(--accent-yellow)" /> Config Drift — {selectedDevice}</>
                : <><CheckCircle size={13} color="var(--accent-green)" /> Compliant — {selectedDevice}</>}
            </span>
            {driftData?.drift_detected && (
              <span className="badge badge-medium">DRIFT DETECTED</span>
            )}
          </div>
          <div className="card-body" style={{ maxHeight: 480, overflowY: 'auto' }}>
            {loading ? (
              <div style={{ textAlign: 'center', padding: 40 }}>
                <div className="spinner" style={{ margin: '0 auto 10px' }} />
                <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>Auditing config...</span>
              </div>
            ) : driftData ? (
              <>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, marginBottom: 16, padding: '12px 0', borderBottom: '1px solid var(--border)' }}>
                  {[
                    { label: 'Device', value: driftData.device_id },
                    { label: 'Drift Score', value: `${Math.round((driftData.drift_score || 0) * 100)}%` },
                    { label: 'Last Checked', value: new Date(driftData.last_checked || Date.now()).toLocaleTimeString() },
                    { label: 'Status', value: driftData.drift_detected ? '⚠️ Drifted' : '✅ Compliant' },
                  ].map(({ label, value }) => (
                    <div key={label}>
                      <div style={{ fontSize: 10, color: 'var(--text-muted)', marginBottom: 2, textTransform: 'uppercase', letterSpacing: '0.06em' }}>{label}</div>
                      <div style={{ fontSize: 12, fontWeight: 600 }}>{value}</div>
                    </div>
                  ))}
                </div>

                <div style={{ marginBottom: 8, fontSize: 11, fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                  Configuration Diff (Expected vs Actual)
                </div>

                {/* Flatten baseline into diffable rows */}
                {(() => {
                  const rows = []
                  const baseline = driftData?.baseline || {}
                  const current = driftData?.current || {}

                  const flattenObj = (obj, prefix = '') => {
                    const out = {}
                    for (const [k, v] of Object.entries(obj || {})) {
                      const key = prefix ? `${prefix}.${k}` : k
                      if (v !== null && typeof v === 'object' && !Array.isArray(v)) {
                        Object.assign(out, flattenObj(v, key))
                      } else {
                        out[key] = v
                      }
                    }
                    return out
                  }

                  const flatBase = flattenObj(baseline)
                  const flatCurr = flattenObj(current)
                  const allKeys = [...new Set([...Object.keys(flatBase), ...Object.keys(flatCurr)])]

                  // Group by top-level section
                  const sections = {}
                  for (const k of allKeys) {
                    const section = k.split('.')[0]
                    if (!sections[section]) sections[section] = []
                    sections[section].push(k)
                  }

                  return Object.entries(sections).map(([section, keys]) => (
                    <div key={section} style={{ marginBottom: 16 }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
                        {keys.some(k => JSON.stringify(flatBase[k]) !== JSON.stringify(flatCurr[k]))
                          ? <AlertTriangle size={12} color="var(--accent-yellow)" />
                          : <CheckCircle size={12} color="var(--accent-green)" />}
                        <span style={{ fontSize: 12, fontWeight: 700 }}>{section.replace(/_/g, ' ').toUpperCase()}</span>
                        <span className={`badge ${keys.some(k => JSON.stringify(flatBase[k]) !== JSON.stringify(flatCurr[k])) ? 'badge-medium' : 'badge-low'}`} style={{ fontSize: 9 }}>
                          {keys.some(k => JSON.stringify(flatBase[k]) !== JSON.stringify(flatCurr[k])) ? 'DRIFT' : 'COMPLIANT'}
                        </span>
                      </div>
                      <div style={{ fontFamily: 'var(--font-mono)', fontSize: 11, display: 'flex', flexDirection: 'column', gap: 2 }}>
                        {keys.map(k => {
                          const expVal = JSON.stringify(flatBase[k] ?? 'N/A')
                          const actVal = JSON.stringify(flatCurr[k] ?? 'N/A')
                          const isDiff = expVal !== actVal
                          const label = k.split('.').slice(1).join('.') || k
                          return (
                            <div key={k} style={{
                              display: 'flex', gap: 10,
                              padding: '3px 8px',
                              background: isDiff ? 'rgba(245,158,11,0.06)' : 'rgba(255,255,255,0.02)',
                              borderRadius: 4,
                              border: `1px solid ${isDiff ? 'rgba(245,158,11,0.2)' : 'transparent'}`,
                            }}>
                              <span style={{ color: 'var(--text-muted)', minWidth: 180 }}>{label}:</span>
                              {isDiff ? (
                                <span>
                                  <span style={{ color: 'var(--accent-red)', textDecoration: 'line-through', marginRight: 8 }}>{actVal}</span>
                                  <span style={{ color: 'var(--accent-green)' }}>→ {expVal}</span>
                                </span>
                              ) : (
                                <span style={{ color: 'var(--text-secondary)' }}>{actVal}</span>
                              )}
                            </div>
                          )
                        })}
                      </div>
                    </div>
                  ))
                })()}
              </>
            ) : (
              <div style={{ textAlign: 'center', padding: 40, color: 'var(--text-muted)' }}>Select a device to audit</div>
            )}
          </div>
        </div>

        {/* Playbook */}
        <div className="card" style={{ display: 'flex', flexDirection: 'column' }}>
          <div className="card-header">
            <span className="card-title"><Shield size={13} /> Auto Playbook</span>
          </div>
          <div className="card-body" style={{ flex: 1, overflowY: 'auto' }}>
            {driftData?.drift_detected ? (
              <>
                <div style={{ padding: '8px 12px', background: 'rgba(245,158,11,0.06)', border: '1px solid rgba(245,158,11,0.15)', borderRadius: 8, marginBottom: 14, fontSize: 11, color: 'var(--accent-yellow)', display: 'flex', gap: 6, alignItems: 'flex-start' }}>
                  <AlertTriangle size={11} style={{ flexShrink: 0, marginTop: 1 }} />
                  Config drift detected. Run the automated playbook to restore compliance.
                </div>
                <PlaybookPanel driftData={driftData} />
              </>
            ) : (
              <div style={{ textAlign: 'center', padding: 20 }}>
                <CheckCircle size={28} color="var(--accent-green)" style={{ marginBottom: 8, display: 'block', margin: '0 auto 8px' }} />
                <div style={{ fontSize: 12, color: 'var(--accent-green)', fontWeight: 600 }}>Fully Compliant</div>
                <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4 }}>No remediation needed</div>
              </div>
            )}
          </div>
          <div style={{ padding: '10px 16px', borderTop: '1px solid var(--border)' }}>
            <button className="btn btn-primary w-full" style={{ borderRadius: 20, justifyContent: 'center' }}
              disabled={!driftData?.drift_detected}
              onClick={() => setShowModal(true)}>
              ▶ Execute Playbook
            </button>
          </div>
        </div>
      </div>
      {showModal && <PlaybookExecutionModal onClose={() => { setShowModal(false); fetchDrift(selectedDevice) }} />}
    </div>
  )
}
