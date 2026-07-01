import React, { useState, useEffect, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AlertTriangle, Clock, TrendingUp, Shield, Activity,
  Wifi, Server, Zap, Eye, ArrowRight, CheckCircle,
  Radio, Target, Users
} from 'lucide-react'
import { useApp } from '../App.jsx'
import {
  AreaChart, Area, LineChart, Line, XAxis, YAxis,
  Tooltip, ResponsiveContainer, CartesianGrid, ReferenceLine
} from 'recharts'

// ── Countdown Timer ────────────────────────────────────────────────────────
function TTICountdown({ minutes }) {
  const [secs, setSecs] = useState(minutes * 60)
  useEffect(() => {
    setSecs(minutes * 60)
    const t = setInterval(() => setSecs(s => Math.max(0, s - 1)), 1000)
    return () => clearInterval(t)
  }, [minutes])

  const m = Math.floor(secs / 60)
  const s = secs % 60
  const pct = (secs / (minutes * 60)) * 100
  const color = pct > 60 ? 'var(--accent-green)' : pct > 30 ? 'var(--accent-yellow)' : 'var(--accent-red)'

  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 4 }}>
      <div style={{ position: 'relative', width: 64, height: 64 }}>
        <svg width="64" height="64" style={{ transform: 'rotate(-90deg)' }}>
          <circle cx="32" cy="32" r="28" fill="none" stroke="rgba(255,255,255,0.05)" strokeWidth="4" />
          <circle cx="32" cy="32" r="28" fill="none" stroke={color} strokeWidth="4"
            strokeDasharray={`${2 * Math.PI * 28}`}
            strokeDashoffset={`${2 * Math.PI * 28 * (1 - pct / 100)}`}
            strokeLinecap="round"
            style={{ transition: 'stroke-dashoffset 1s linear, stroke 1s' }} />
        </svg>
        <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', flexDirection: 'column' }}>
          <span style={{ fontSize: 13, fontWeight: 800, color, lineHeight: 1 }}>{m}:{s.toString().padStart(2,'0')}</span>
        </div>
      </div>
      <span style={{ fontSize: 9, color: 'var(--text-muted)', letterSpacing: '0.08em', textTransform: 'uppercase' }}>to impact</span>
    </div>
  )
}

// ── Mission Control Card (Q1/Q2/Q3) ────────────────────────────────────────
function MissionControlPanel({ alerts, metrics }) {
  const navigate = useNavigate();
  const top = alerts.find(a => a.fault_type !== 'NORMAL') || alerts[0]
  const sevColor = {
    CRITICAL: 'var(--severity-critical)', HIGH: 'var(--severity-high)',
    MEDIUM: 'var(--severity-medium)', LOW: 'var(--severity-low)',
  }[top?.severity] || 'var(--accent-blue)'

  const handleCopilot = () => {
    localStorage.setItem('pending_explain_alert', JSON.stringify(top))
    navigate('/copilot')
  }

  const q1Answer = top && top.fault_type !== 'NORMAL'
    ? `${top.fault_type.replace(/_/g,' ')} on ${top.device_id}`
    : 'No imminent failures detected — network nominal'

  const q2Signals = top?.contributing_signals?.slice(0, 3) || ['No signals']

  const q3Actions = top?.recommended_actions?.length > 0 
    ? top.recommended_actions 
    : ['Monitor telemetry — system is healthy', 'All predictive thresholds within bounds', 'No operator action required at this time']

  return (
    <div style={{
      background: 'linear-gradient(135deg, rgba(15,20,40,0.8) 0%, rgba(25,30,60,0.6) 100%)',
      border: '1px solid rgba(59,130,246,0.2)',
      borderRadius: 'var(--radius-lg)',
      padding: '20px 24px',
      position: 'relative',
      overflow: 'hidden',
      backdropFilter: 'blur(20px)',
    }}>
      {/* Ambient glow */}
      <div style={{
        position: 'absolute', top: -60, right: -60, width: 200, height: 200,
        background: `radial-gradient(circle, ${sevColor}18 0%, transparent 70%)`,
        borderRadius: '50%', pointerEvents: 'none',
      }} />

      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 18 }}>
        <Target size={16} color="var(--accent-blue)" />
        <span style={{ fontSize: 13, fontWeight: 700, letterSpacing: '0.04em' }}>MISSION CONTROL</span>
        <span style={{ marginLeft: 'auto', fontSize: 10, color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>
          {new Date().toLocaleTimeString()} · LIVE
        </span>
        {top && top.fault_type !== 'NORMAL' && top.tti_minutes && (
          <TTICountdown minutes={top.tti_minutes} />
        )}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 16 }}>
        {/* Q1 */}
        <div style={{ padding: '14px 16px', background: 'rgba(255,255,255,0.03)', borderRadius: 'var(--radius)', border: '1px solid rgba(255,255,255,0.06)' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 10 }}>
            <div style={{ width: 20, height: 20, borderRadius: '50%', background: 'rgba(59,130,246,0.2)', border: '1px solid rgba(59,130,246,0.4)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 10, fontWeight: 800, color: 'var(--accent-blue)' }}>Q1</div>
            <span style={{ fontSize: 10, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.08em' }}>What will fail next?</span>
          </div>
          <div style={{ fontSize: 13, fontWeight: 700, color: top?.fault_type !== 'NORMAL' ? sevColor : 'var(--accent-green)', lineHeight: 1.5, marginBottom: 6 }}>
            {q1Answer}
          </div>
          {top && top.fault_type !== 'NORMAL' && (
            <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
              <span className={`badge badge-${(top.severity||'low').toLowerCase()}`}>{top.severity}</span>
              <span style={{ fontSize: 11, fontWeight: 700, color: sevColor }}>{Math.round((top.confidence||0)*100)}% conf</span>
            </div>
          )}
          {(!top || top.fault_type === 'NORMAL') && (
            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <CheckCircle size={13} color="var(--accent-green)" />
              <span style={{ fontSize: 11, color: 'var(--accent-green)' }}>All systems nominal</span>
            </div>
          )}
        </div>

        {/* Q2 */}
        <div style={{ padding: '14px 16px', background: 'rgba(255,255,255,0.03)', borderRadius: 'var(--radius)', border: '1px solid rgba(255,255,255,0.06)' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 10 }}>
            <div style={{ width: 20, height: 20, borderRadius: '50%', background: 'rgba(168,85,247,0.2)', border: '1px solid rgba(168,85,247,0.4)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 10, fontWeight: 800, color: 'var(--accent-purple)' }}>Q2</div>
            <span style={{ fontSize: 10, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.08em' }}>Why is risk elevated?</span>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
            {q2Signals.map((sig, i) => (
              <div key={i} style={{ display: 'flex', alignItems: 'flex-start', gap: 6, fontSize: 11, color: 'var(--text-secondary)' }}>
                <span style={{ width: 4, height: 4, borderRadius: '50%', background: 'var(--accent-purple)', marginTop: 5, flexShrink: 0 }} />
                <span style={{ fontFamily: 'var(--font-mono)', fontSize: 10 }}>{sig}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Q3 */}
        <div style={{ padding: '14px 16px', background: 'rgba(255,255,255,0.03)', borderRadius: 'var(--radius)', border: '1px solid rgba(255,255,255,0.06)' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 10 }}>
            <div style={{ width: 20, height: 20, borderRadius: '50%', background: 'rgba(34,197,94,0.2)', border: '1px solid rgba(34,197,94,0.4)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 10, fontWeight: 800, color: 'var(--accent-green)' }}>Q3</div>
            <span style={{ fontSize: 10, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.08em' }}>What action to take?</span>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
            {q3Actions.map((action, i) => (
              <div key={i} style={{ display: 'flex', alignItems: 'flex-start', gap: 7, fontSize: 11 }}>
                <span style={{ width: 16, height: 16, borderRadius: '50%', background: 'rgba(34,197,94,0.15)', border: '1px solid rgba(34,197,94,0.3)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 9, fontWeight: 700, color: 'var(--accent-green)', flexShrink: 0, marginTop: 1 }}>{i+1}</span>
                <span style={{ color: 'var(--text-secondary)', lineHeight: 1.4 }}>{action}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {top && top.fault_type !== 'NORMAL' && (
        <div style={{ marginTop: 14, display: 'flex', justifyContent: 'flex-end' }}>
            <button className="btn btn-primary btn-sm" style={{ borderRadius: 20 }} onClick={handleCopilot}>
              <Zap size={12} /> Deep AI Analysis <ArrowRight size={11} />
            </button>
        </div>
      )}
    </div>
  )
}

// ── Stat Card ──────────────────────────────────────────────────────────────
function StatCard({ label, value, sub, color, icon: Icon, pulse }) {
  return (
    <div className="stat-card" style={{ '--accent-color': color }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
        <span className="stat-label">{label}</span>
        {Icon && <Icon size={14} color={color} style={{ opacity: 0.7 }} />}
      </div>
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 8 }}>
        <div className="stat-value" style={{ color }}>{value}</div>
        {pulse && <span style={{ width: 8, height: 8, borderRadius: '50%', background: color, boxShadow: `0 0 8px ${color}`, animation: 'pulse-green 1.5s infinite', display: 'inline-block' }} />}
      </div>
      {sub && <div className="stat-sub">{sub}</div>}
    </div>
  )
}

// ── SLA Impact Strip ───────────────────────────────────────────────────────
function SLAImpactStrip({ alerts }) {
  const critical = alerts.filter(a => a.severity === 'CRITICAL' && a.fault_type !== 'NORMAL')
  if (critical.length === 0) return null

  const top = critical[0]
  const servicesCount = top.exact_counts?.affected_services || 0;
  const users         = top.exact_counts?.impacted_users || 0;

  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: 16,
      padding: '10px 20px',
      background: 'linear-gradient(90deg, rgba(239,68,68,0.08), rgba(249,115,22,0.04))',
      border: '1px solid rgba(239,68,68,0.2)',
      borderRadius: 'var(--radius)',
    }}>
      <AlertTriangle size={16} color="var(--accent-red)" />
      <div style={{ flex: 1, display: 'flex', gap: 20, alignItems: 'center', flexWrap: 'wrap' }}>
        <span style={{ fontSize: 12, fontWeight: 700, color: 'var(--severity-critical)' }}>
          ACTIVE: {top.fault_type?.replace(/_/g, ' ')}
        </span>
        <div style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 11, color: 'var(--text-secondary)' }}>
          <Users size={11} />
          <span>{users} real-time impacted users</span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 11, color: 'var(--text-secondary)' }}>
          <Server size={11} />
          <span>{servicesCount} critical services degraded</span>
        </div>
        <div style={{ display: 'flex', gap: 5 }}>
          <span style={{ fontFamily: 'var(--font-mono)', fontSize: 10, color: 'var(--accent-cyan)', padding: '1px 6px', background: 'rgba(6,182,212,0.08)', borderRadius: 4, border: '1px solid rgba(6,182,212,0.15)' }}>{top.device_id}</span>
        </div>
      </div>
      <a href="/alerts" style={{ textDecoration: 'none' }}>
        <button className="btn btn-danger btn-sm">View Alerts <ArrowRight size={10} /></button>
      </a>
    </div>
  )
}

// ── Metrics Chart ──────────────────────────────────────────────────────────
function MetricsChart({ data }) {
  if (!data || data.length === 0) return (
    <div style={{ height: 160, display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-muted)', fontSize: 12 }}>
      Simulator initializing — data incoming shortly...
    </div>
  )

  const byDevice = {}
  data.forEach(m => {
    if (!byDevice[m.device_id]) byDevice[m.device_id] = []
    byDevice[m.device_id].push({ ts: m.ts, util: m.util_out_pct })
  })

  const devices = Object.keys(byDevice).slice(0, 4)
  const maxLen = Math.max(...devices.map(d => byDevice[d].length))
  const chartData = []
  for (let i = 0; i < Math.min(maxLen, 30); i++) {
    const pt = { i }
    devices.forEach(d => {
      const arr = byDevice[d]
      pt[d] = arr[Math.floor(i * arr.length / maxLen)]?.util || 0
    })
    chartData.push(pt)
  }
  const colors = ['#3b82f6', '#06b6d4', '#a855f7', '#f97316']

  return (
    <ResponsiveContainer width="100%" height={160}>
      <AreaChart data={chartData} margin={{ top: 4, right: 4, bottom: 0, left: -20 }}>
        <defs>
          {devices.map((d, i) => (
            <linearGradient key={d} id={`grad-${i}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%"  stopColor={colors[i]} stopOpacity={0.2} />
              <stop offset="95%" stopColor={colors[i]} stopOpacity={0} />
            </linearGradient>
          ))}
        </defs>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="i" hide />
        <YAxis domain={[0, 100]} tickFormatter={v => `${v}%`} />
        <ReferenceLine y={80} stroke="rgba(249,115,22,0.4)" strokeDasharray="4 2" />
        <Tooltip formatter={(v, k) => [`${v?.toFixed(1)}%`, k]}
          contentStyle={{ background: 'var(--bg-panel)', border: '1px solid var(--border)', borderRadius: 8, fontSize: 11 }} />
        {devices.map((d, i) => (
          <Area key={d} type="monotone" dataKey={d} stroke={colors[i]}
            fill={`url(#grad-${i})`} strokeWidth={2} dot={false} />
        ))}
      </AreaChart>
    </ResponsiveContainer>
  )
}

// ── Latency Chart ──────────────────────────────────────────────────────────
function LatencyChart({ data }) {
  if (!data || data.length === 0) return (
    <div style={{ height: 130, display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-muted)', fontSize: 12 }}>
      No latency data yet...
    </div>
  )
  const pairs = [...new Set(data.map(d => `${d.src_device}→${d.dst_device}`))].slice(0, 3)
  const byPair = {}
  data.forEach(m => {
    const key = `${m.src_device}→${m.dst_device}`
    if (!byPair[key]) byPair[key] = []
    byPair[key].push(m.rtt_ms)
  })
  const max = Math.max(...pairs.map(p => byPair[p]?.length || 0))
  const chartData = Array.from({ length: Math.min(max, 30) }, (_, i) => {
    const pt = { i }
    pairs.forEach(p => {
      const arr = byPair[p] || []
      const k = p.split('→')[0].split('-')[0] || p.split('→')[0]
      pt[k] = arr[Math.floor(i * arr.length / Math.min(max, 30))] || 0
    })
    return pt
  })
  const colors = ['#06b6d4', '#a855f7', '#22c55e', '#f97316', '#3b82f6', '#ef4444']
  const keys = pairs.map(p => p.split('→')[0].split('-')[0] || p.split('→')[0])

  return (
    <ResponsiveContainer width="100%" height={130}>
      <LineChart data={chartData} margin={{ top: 4, right: 4, bottom: 0, left: -20 }}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="i" hide />
        <YAxis tickFormatter={v => `${v}ms`} />
        <ReferenceLine y={100} stroke="rgba(245,158,11,0.5)" strokeDasharray="4 2" />
        <Tooltip contentStyle={{ background: 'var(--bg-panel)', border: '1px solid var(--border)', borderRadius: 8, fontSize: 11 }} />
        {keys.map((k, i) => (
          <Line key={k} type="monotone" dataKey={k} stroke={colors[i]} strokeWidth={2} dot={false} />
        ))}
      </LineChart>
    </ResponsiveContainer>
  )
}

// ── Device Status ──────────────────────────────────────────────────────────
function DeviceStatus({ devices, topology }) {
  // Use dynamically available devices from the metrics
  const devList = devices && devices.length > 0 
    ? [...new Set(devices.map(d => d.device_id))].sort()
    : []

  const getRole = (dev) => {
    return topology?.devices?.[dev]?.role || 'Router'
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      {devList.map(dev => {
        const devData = devices?.find(d => d.device_id === dev)
        const util = devData ? devData.util_out_pct : null
        const status = util === null ? 'up' : util > 90 ? 'critical' : util > 75 ? 'warning' : 'up'
        return (
          <div key={dev} style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '7px 12px', background: 'rgba(255,255,255,0.02)', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border)', transition: 'all var(--transition)' }}>
            <div className={`status-dot ${status}`} />
            <span style={{ fontFamily: 'var(--font-mono)', fontSize: 11, flex: 1 }}>{dev}</span>
            <span style={{ fontSize: 10, color: 'var(--text-muted)' }}>{getRole(dev)}</span>
            {util !== null ? (
              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <div style={{ width: 40, height: 3, background: 'var(--border)', borderRadius: 2 }}>
                  <div style={{ height: '100%', width: `${Math.min(util, 100)}%`, background: util > 90 ? 'var(--accent-red)' : util > 75 ? 'var(--accent-yellow)' : 'var(--accent-green)', borderRadius: 2 }} />
                </div>
                <span style={{ fontSize: 11, fontWeight: 700, color: util > 90 ? 'var(--accent-red)' : util > 75 ? 'var(--accent-yellow)' : 'var(--accent-green)', width: 28, textAlign: 'right' }}>
                  {util.toFixed(0)}%
                </span>
              </div>
            ) : (
              <span style={{ fontSize: 10, color: 'var(--accent-green)' }}>OK</span>
            )}
          </div>
        )
      })}
    </div>
  )
}

// ── Alert Mini Feed ────────────────────────────────────────────────────────
function AlertFeed({ alerts }) {
  const active = alerts.filter(a => a.fault_type !== 'NORMAL').slice(0, 6)
  if (active.length === 0) return (
    <div style={{ padding: 24, textAlign: 'center', color: 'var(--text-muted)', fontSize: 12 }}>
      <CheckCircle size={24} color="var(--accent-green)" style={{ marginBottom: 8, display: 'block', margin: '0 auto 8px' }} />
      No active predictive alerts
    </div>
  )
  return active.map((a, i) => {
    const sevColor = { CRITICAL: 'var(--severity-critical)', HIGH: 'var(--severity-high)', MEDIUM: 'var(--severity-medium)', LOW: 'var(--severity-low)' }[a.severity] || 'var(--accent-blue)'
    return (
      <div key={i} className="alert-item" style={{ '--sev-color': sevColor }}>
        <div className="alert-header">
          <span className="alert-title" style={{ fontSize: 12 }}>{a.fault_type?.replace(/_/g, ' ')}</span>
          <span className={`badge badge-${(a.severity || 'low').toLowerCase()}`}>{a.severity}</span>
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          <span className="alert-device">{a.device_id}</span>
          {a.tti_minutes && <span className="alert-tti"><Clock size={9} />{a.tti_minutes}m</span>}
          <span style={{ marginLeft: 'auto', fontSize: 11, fontWeight: 700, color: sevColor }}>{Math.round((a.confidence || 0) * 100)}%</span>
        </div>
        <div className="conf-bar" style={{ marginTop: 4 }}>
          <div className="conf-bar-fill" style={{ width: `${(a.confidence || 0) * 100}%`, background: sevColor }} />
        </div>
      </div>
    )
  })
}

export default function Dashboard() {
  const [topology, setTopology] = useState(null)

  useEffect(() => {
    fetch('/api/topology')
      .then(r => r.json())
      .then(setTopology)
      .catch(() => {})
  }, [])

  const { alerts, globalMetrics } = useApp()
  const metrics = globalMetrics
  const loading = !metrics.interface.length

  const critical      = alerts.filter(a => a.severity === 'CRITICAL').length
  const high          = alerts.filter(a => a.severity === 'HIGH').length
  const activeAlerts  = alerts.filter(a => a.fault_type !== 'NORMAL').length

  const avgUtil = metrics.interface.length
    ? (metrics.interface.reduce((s, m) => s + (m.util_out_pct || 0), 0) / metrics.interface.length).toFixed(1)
    : '--'
  const avgRtt = metrics.latency.length
    ? (metrics.latency.reduce((s, m) => s + (m.rtt_ms || 0), 0) / metrics.latency.length).toFixed(1)
    : '--'
  const tunnelsDegraded = metrics.tunnels.filter(t => t.state !== 'UP').length

  const latestByDevice = {}
  metrics.interface.forEach(m => {
    if (!latestByDevice[m.device_id] || m.ts > latestByDevice[m.device_id].ts)
      latestByDevice[m.device_id] = m
  })
  const deviceList = Object.values(latestByDevice)

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>

      {/* Mission Control */}
      <MissionControlPanel alerts={alerts} metrics={metrics} />

      {/* SLA Impact Strip */}
      <SLAImpactStrip alerts={alerts} />

      {/* KPI Stats Row */}
      <div className="grid grid-4" style={{ gap: 12 }}>
        <StatCard label="Critical Alerts" value={critical} sub="Immediate action required"
          color="var(--accent-red)" icon={AlertTriangle} pulse={critical > 0} />
        <StatCard label="High Priority" value={high} sub="Act within 15 minutes"
          color="var(--accent-orange)" icon={TrendingUp} />
        <StatCard label="Avg Utilization" value={`${avgUtil}%`} sub="All interfaces"
          color="var(--accent-blue)" icon={Activity} />
        <StatCard label="Avg RTT" value={`${avgRtt}ms`} sub="Branch → Hub latency"
          color="var(--accent-cyan)" icon={Wifi} />
      </div>

      {/* Secondary stats */}
      <div className="grid grid-4" style={{ gap: 12 }}>
        <StatCard label="Config Drift Risk" value={`${alerts[0]?.correlated_context?.config_drift_score || 0}%`} sub="Real-time compliance score"
          color="var(--accent-purple)" icon={Eye} pulse={alerts[0]?.correlated_context?.config_drift_score > 50} />
        <StatCard label="Digital Twin Impact" value={alerts[0]?.correlated_context?.digital_twin_impact?.split(':')[0] || "Nominal"}
          sub={alerts[0]?.correlated_context?.digital_twin_impact?.includes(':') ? alerts[0]?.correlated_context?.digital_twin_impact?.split(':')[1].trim() : 'Simulated blast radius'}
          color={alerts[0]?.correlated_context?.digital_twin_impact?.includes('High') ? 'var(--accent-red)' : 'var(--accent-green)'} icon={Radio} />
        <StatCard label="Active Fault Events" value={activeAlerts} sub="Ranked by AI engine"
          color="var(--accent-orange)" icon={Server} />
        <StatCard label="Air-Gap Enforced" value="LOCKED" sub="Zero outbound connections"
          color="var(--accent-green)" icon={Shield} pulse />
      </div>

      {/* Main content grid */}
      <div style={{ display: 'grid', gridTemplateColumns: '2fr 1.3fr', gap: 16 }}>
        {/* Left: Charts */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="card">
            <div className="card-header">
              <span className="card-title"><Activity size={14} /> Interface Utilization</span>
              <div style={{ display: 'flex', align: 'center', gap: 12, fontSize: 10, color: 'var(--text-muted)' }}>
                <span style={{ color: 'rgba(249,115,22,0.7)' }}>— 80% threshold</span>
                <span>Last 60 min</span>
              </div>
            </div>
            <div className="card-body">
              <MetricsChart data={metrics.interface} />
            </div>
          </div>

          <div className="card">
            <div className="card-header">
              <span className="card-title"><Wifi size={14} /> Branch RTT Latency</span>
              <div style={{ display: 'flex', gap: 12, fontSize: 10, color: 'var(--text-muted)' }}>
                <span style={{ color: 'rgba(245,158,11,0.7)' }}>— 100ms SLA</span>
                <span>ms</span>
              </div>
            </div>
            <div className="card-body">
              <LatencyChart data={metrics.latency} />
            </div>
          </div>
        </div>

        {/* Right: Alerts + Devices */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="card" style={{ flex: 1, display: 'flex', flexDirection: 'column' }}>
            <div className="card-header">
              <span className="card-title"><AlertTriangle size={14} /> Predictive Alerts</span>
              <a href="/alerts" style={{ textDecoration: 'none' }}>
                <span style={{ fontSize: 11, color: 'var(--accent-blue)', cursor: 'pointer' }}>View all →</span>
              </a>
            </div>
            <div className="scroll-list" style={{ flex: 1, maxHeight: 240 }}>
              <AlertFeed alerts={alerts} />
            </div>
          </div>

          <div className="card">
            <div className="card-header">
              <span className="card-title"><Server size={14} /> Device Status</span>
              <div style={{ display: 'flex', gap: 6 }}>
                <span className="badge badge-low" style={{ background: 'rgba(34,197,94,0.1)', color: 'var(--accent-green)', border: '1px solid rgba(34,197,94,0.2)' }}>{deviceList.length} Online</span>
                {tunnelsDegraded > 0 && <span className="badge badge-high">{tunnelsDegraded} degraded</span>}
              </div>
            </div>
            <div className="card-body">
              <DeviceStatus devices={deviceList} topology={topology} />
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
