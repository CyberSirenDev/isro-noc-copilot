import React, { useState, useEffect } from 'react'
import { Zap, Play, Square, AlertOctagon } from 'lucide-react'

const BASE_SCENARIOS = [
  { id: 'progressive_congestion', name: 'Progressive Congestion', color: 'var(--accent-orange)', icon: '📈', duration: 120 },
  { id: 'bgp_route_flap',         name: 'BGP Route Flap',         color: 'var(--accent-red)',    icon: '⚡', duration: 90 },
  { id: 'mpls_underlay_failure',  name: 'MPLS Underlay Failure',  color: 'var(--accent-purple)', icon: '🔴', duration: 90 },
  { id: 'latency_drift',          name: 'Latency Drift',          color: 'var(--accent-cyan)',   icon: '📊', duration: 120 },
  { id: 'dynamic_chaos',          name: 'AI Chaos Generator',     desc: 'AI-generated dynamic failure based on active topology', color: 'var(--severity-critical)', icon: '🌀', duration: 120 },
]

export default function FaultSim() {
  const [scenarios, setScenarios] = useState(BASE_SCENARIOS)
  const [active, setActive]       = useState({})
  const [log, setLog]             = useState([])
  const [loading, setLoading]     = useState({})

  useEffect(() => {
    fetch('/api/faults/logs')
      .then(r => r.json())
      .then(data => { if (data.logs) setLog(data.logs) })
      .catch(() => {})
      
    fetch('/api/topology')
      .then(r => r.json())
      .then(data => {
         if (!data.devices) return;
         const devs = Object.keys(data.devices);
         const firstCE = devs.find(d => d.includes("ce")) || devs[0] || "Branch";
         const firstHub = devs.find(d => d.includes("pe") || d.includes("hub")) || devs[1] || "Hub";
         
         setScenarios([
            { id: 'progressive_congestion', name: 'Progressive Congestion', desc: `Slow traffic buildup on ${firstCE} → ${firstHub} link reaching saturation`, color: 'var(--accent-orange)', icon: '📈', duration: 120 },
            { id: 'bgp_route_flap',         name: 'BGP Route Flap',         desc: `BGP session flapping on ${firstCE} with downstream path cascade`, color: 'var(--accent-red)',    icon: '⚡', duration: 90 },
            { id: 'mpls_underlay_failure',  name: 'MPLS Underlay Failure',  desc: `LDP session failure on ${firstHub} link with tunnel degradation`,    color: 'var(--accent-purple)', icon: '🔴', duration: 90 },
            { id: 'latency_drift',          name: 'Latency Drift',          desc: `Gradual RTT increase on ${firstCE} link (congestion precursor)`,   color: 'var(--accent-cyan)',   icon: '📊', duration: 120 },
            { id: 'dynamic_chaos',          name: 'AI Chaos Generator',     desc: 'AI-generated dynamic failure (e.g., Control Plane Memory Leak)', color: 'var(--severity-critical)', icon: '🌀', duration: 120 },
         ])
      })
      .catch(console.error)
  }, [])


  const inject = async (scenario) => {
    setLoading(prev => ({ ...prev, [scenario.id]: true }))
    try {
      const body = { scenario: scenario.id, auto_clear_sec: scenario.duration }
      if (scenario.id === 'dynamic_chaos') {
         body.location = "hub-pe01"
         body.failure = "Control Plane Memory Leak"
         body.duration = scenario.duration
         body.expected = "BGP flap and tunnel degradation"
      }
      await fetch('/api/faults/inject', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      setActive(prev => ({ ...prev, [scenario.id]: { ...scenario, injected_at: Date.now(), auto_clear: scenario.duration } }))
      setLog(prev => [{ ts: new Date().toLocaleString('sv-SE'), action: 'INJECT', scenario: scenario.name, label: scenario.id.toUpperCase() }, ...prev].slice(0,50))
      setTimeout(() => {
        setActive(prev => { const n={...prev}; delete n[scenario.id]; return n })
        setLog(prev => [{ ts: new Date().toLocaleString('sv-SE'), action: 'CLEAR', scenario: scenario.name, label: 'NORMAL' }, ...prev].slice(0,50))
      }, scenario.duration * 1000)
    } catch {}
    setLoading(prev => ({ ...prev, [scenario.id]: false }))
  }

  const clear = async (scenarioId, name) => {
    await fetch(`/api/faults/${scenarioId}`, { method: 'DELETE' }).catch(()=>{})
    setActive(prev => { const n={...prev}; delete n[scenarioId]; return n })
    setLog(prev => [{ ts: new Date().toLocaleString('sv-SE'), action: 'CLEAR', scenario: name, label: 'NORMAL' }, ...prev].slice(0,50))
  }

  return (
    <div style={{ display:'flex', gap: 16, height:'calc(100vh - 100px)' }}>
      {/* Scenario Grid */}
      <div style={{ flex: 1, display:'flex', flexDirection:'column', gap: 14 }}>
        <div className="card" style={{ padding: 0, overflow:'visible' }}>
          <div className="card-header">
            <span className="card-title"><Zap size={13} /> Fault Injection Simulator</span>
            <span style={{ fontSize: 11, color:'var(--text-muted)' }}>
              {Object.keys(active).length} active faults
            </span>
          </div>
          <div style={{ padding: 16 }}>
            <div style={{ display:'flex', flexDirection:'column', gap: 10 }}>
              {scenarios.map(sc => {
                const isActive = !!active[sc.id]
                const elapsed = isActive ? Math.floor((Date.now() - active[sc.id].injected_at) / 1000) : 0
                return (
                  <div key={sc.id} style={{
                    display:'flex', alignItems:'center', gap: 14,
                    padding:'14px 16px',
                    background: isActive ? `${sc.color}10` : 'var(--bg-base)',
                    border: `1px solid ${isActive ? sc.color + '60' : 'var(--border)'}`,
                    borderRadius:'var(--radius)',
                    transition:'all 200ms',
                  }}>
                    <span style={{ fontSize: 22, flexShrink: 0 }}>{sc.icon}</span>
                    <div style={{ flex: 1 }}>
                      <div style={{ fontSize: 13, fontWeight: 700, color: isActive ? sc.color : 'var(--text-primary)', marginBottom: 3 }}>
                        {sc.name}
                        {isActive && <span style={{ fontSize: 10, marginLeft: 8, background: sc.color+'20', color: sc.color, padding:'2px 6px', borderRadius: 20, fontWeight: 600 }}>
                          ACTIVE {elapsed}s / {sc.duration}s
                        </span>}
                      </div>
                      <div style={{ fontSize: 11, color:'var(--text-muted)' }}>{sc.desc}</div>
                      {isActive && (
                        <div style={{ marginTop: 6, height: 4, background:'var(--border)', borderRadius: 2, overflow:'hidden' }}>
                          <div style={{ height:'100%', background: sc.color, borderRadius: 2, width:`${(elapsed/sc.duration)*100}%`, transition:'width 1s linear' }} />
                        </div>
                      )}
                    </div>
                    {isActive ? (
                      <button className="btn btn-danger btn-sm" onClick={() => clear(sc.id, sc.name)}>
                        <Square size={11} /> Clear
                      </button>
                    ) : (
                      <button className="btn btn-outline btn-sm" onClick={() => inject(sc)} disabled={loading[sc.id]}>
                        {loading[sc.id] ? <span className="spinner" style={{width:12,height:12}} /> : <Play size={11} />}
                        Inject
                      </button>
                    )}
                  </div>
                )
              })}
            </div>
          </div>
        </div>

        {/* Warning */}
        <div style={{ padding:'12px 16px', background:'rgba(245,158,11,0.06)', border:'1px solid rgba(245,158,11,0.2)', borderRadius:'var(--radius)', fontSize: 12, display:'flex', gap: 10, alignItems:'flex-start' }}>
          <AlertOctagon size={14} color="var(--accent-yellow)" style={{ flexShrink:0, marginTop:1 }} />
          <div>
            <strong style={{ color:'var(--accent-yellow)' }}>Simulation Mode</strong>
            <div style={{ color:'var(--text-secondary)', marginTop: 3 }}>
              Fault injection modifies the telemetry simulator's fault state. All faults auto-clear after the configured duration. Monitor the Alerts and Copilot pages to observe predictive detection.
            </div>
          </div>
        </div>
      </div>

      {/* Event Log */}
      <div style={{ width: 300 }}>
        <div className="card" style={{ height:'100%', display:'flex', flexDirection:'column' }}>
          <div className="card-header">
            <span className="card-title" style={{ fontSize: 12 }}>📋 Injection Log</span>
          </div>
          <div style={{ flex:1, overflowY:'auto', padding: 12, display:'flex', flexDirection:'column', gap: 6 }}>
            {log.length === 0 && (
              <div style={{ textAlign:'center', color:'var(--text-muted)', fontSize: 12, marginTop: 40 }}>
                No events yet — inject a fault to begin
              </div>
            )}
            {log.map((e, i) => (
              <div key={i} style={{ fontSize: 11, padding:'8px 10px', background:'var(--bg-base)', borderRadius:'var(--radius-sm)', border:'1px solid var(--border)', display:'flex', flexDirection:'column', gap: 3 }}>
                <div style={{ display:'flex', justifyContent:'space-between' }}>
                  <span className={`badge badge-${e.action==='INJECT'?'high':e.action==='AUTO-CLEAR'?'low':'medium'}`} style={{ fontSize: 9 }}>
                    {e.action}
                  </span>
                  <span style={{ color:'var(--text-muted)', fontSize: 10 }}>{e.ts}</span>
                </div>
                <div style={{ color:'var(--text-secondary)' }}>{e.scenario}</div>
                <div style={{ fontFamily:'var(--font-mono)', color:'var(--accent-cyan)', fontSize: 10 }}>{e.label}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
