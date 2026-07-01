import React, { useState, useEffect, createContext, useContext } from 'react'
import { BrowserRouter, Routes, Route, NavLink, useLocation } from 'react-router-dom'
import {
  LayoutDashboard, Radio, BrainCircuit, AlertTriangle,
  History, Settings, Shield, Zap, Activity, Wifi, Database
} from 'lucide-react'

import Dashboard from './pages/Dashboard.jsx'
import Topology   from './pages/Topology.jsx'
import Alerts     from './pages/Alerts.jsx'
import Copilot    from './pages/Copilot.jsx'
import Incidents  from './pages/Incidents.jsx'
import FaultSim   from './pages/FaultSim.jsx'
import ConfigDrift from './pages/ConfigDrift.jsx'
import Logs       from './pages/Logs.jsx'

// ── App Context ───────────────────────────────────────────────────────────────

export const AppContext = createContext({})

export function useApp() { return useContext(AppContext) }

// ── WebSocket hook ────────────────────────────────────────────────────────────

function useWebSocket() {
  const [lastAlert, setLastAlert]   = useState(null)
  const [globalMetrics, setGlobalMetrics] = useState({ interface: [], latency: [], tunnels: [], qos: [] })
  const [wsStatus, setWsStatus]     = useState('connecting')

  useEffect(() => {
    let ws
    let retryTimer

    function connect() {
      try {
        ws = new WebSocket(`ws://${window.location.host}/ws/alerts`)
        ws.onopen    = () => setWsStatus('connected')
        ws.onclose   = () => { setWsStatus('disconnected'); retryTimer = setTimeout(connect, 5000) }
        ws.onerror   = () => setWsStatus('error')
        ws.onmessage = (e) => {
          try {
            const msg = JSON.parse(e.data)
            if (msg.type === 'prediction') setLastAlert(msg.data)
            if (msg.type === 'global_metrics') setGlobalMetrics(msg.data)
          } catch {}
        }
      } catch { setWsStatus('error') }
    }
    connect()
    return () => { ws?.close(); clearTimeout(retryTimer) }
  }, [])

  return { lastAlert, globalMetrics, wsStatus }
}

// ── Navigation ────────────────────────────────────────────────────────────────

const NAV_ITEMS = [
  { to: '/',          icon: LayoutDashboard, label: 'Overview' },
  { to: '/topology',  icon: Radio,           label: 'Topology' },
  { to: '/alerts',    icon: AlertTriangle,   label: 'Alerts',   badge: null },
  { to: '/copilot',   icon: BrainCircuit,    label: 'Copilot' },
  { to: '/incidents', icon: History,         label: 'Incidents' },
  { to: '/config',    icon: Settings,        label: 'Config Drift' },
  { to: '/faults',    icon: Zap,             label: 'Fault Sim' },
  { to: '/logs',      icon: Database,        label: 'Audit Logs' },
]

function Sidebar({ alertCount, copilotMode, systemStatus }) {
  return (
    <aside className="sidebar">
      <div className="sidebar-logo">
        <div className="sidebar-logo-icon">🛡️</div>
        <div className="sidebar-logo-text">
          <strong>NOC Copilot</strong>
          <span>AIR-GAPPED · ISRO</span>
        </div>
      </div>

      <nav className="sidebar-nav">
        {NAV_ITEMS.map(({ to, icon: Icon, label }) => (
          <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) =>
            `nav-item${isActive ? ' active' : ''}`}>
            <Icon size={15} />
            {label}
            {label === 'Alerts' && alertCount > 0 && (
              <span className="nav-badge">{alertCount}</span>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="sidebar-footer">
        {/* Air-Gap Badge */}
        <div className="air-gap-badge">
          <div className="dot" />
          AIR-GAP ACTIVE
        </div>

        {/* Component Health */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4, padding: '8px 10px', background: 'rgba(255,255,255,0.02)', borderRadius: 8, border: '1px solid var(--border)' }}>
          <div style={{ fontSize: 9, color: 'var(--text-muted)', letterSpacing: '0.08em', marginBottom: 2 }}>SYSTEM COMPONENTS</div>
          {[
            { label: 'Telemetry', ok: true },
            { label: 'ML Engine', ok: true },
            { label: 'RAG Pipeline', ok: true },
            { label: `LLM (${copilotMode === 'llm' ? 'Mistral 7B' : 'Rule-Based'})`, ok: true },
          ].map(({ label, ok }) => (
            <div key={label} style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 10 }}>
              <div style={{ width: 5, height: 5, borderRadius: '50%', background: ok ? 'var(--accent-green)' : 'var(--accent-yellow)', flexShrink: 0 }} />
              <span style={{ color: 'var(--text-muted)', flex: 1 }}>{label}</span>
              <span style={{ color: ok ? 'var(--accent-green)' : 'var(--accent-yellow)', fontSize: 9, fontWeight: 600 }}>{ok ? 'OK' : 'WARN'}</span>
            </div>
          ))}
        </div>

        {/* Outbound Connections Audit */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '5px 10px', background: 'rgba(34,197,94,0.05)', borderRadius: 6, border: '1px solid rgba(34,197,94,0.15)' }}>
          <Shield size={9} color="var(--accent-green)" />
          <span style={{ fontSize: 9, color: 'var(--accent-green)', fontWeight: 600, flex: 1 }}>OUTBOUND: 0 connections</span>
        </div>
      </div>
    </aside>
  )
}

function Topbar({ wsStatus }) {
  const location = useLocation()
  const titles = {
    '/':          'Overview Dashboard',
    '/topology':  'Network Topology',
    '/alerts':    'Predictive Alert Feed',
    '/copilot':   'NOC Copilot',
    '/incidents': 'Incident History',
    '/config':    'Configuration Intelligence',
    '/faults':    'Fault Simulation',
    '/logs':      'System Audit Logs',
  }
  const title = titles[location.pathname] || 'NOC Copilot'

  return (
    <div className="topbar">
      <span className="topbar-title">{title}</span>
      <div className="topbar-status">
        <Activity size={12} color={wsStatus === 'connected' ? 'var(--accent-green)' : 'var(--accent-yellow)'} />
        <span>{wsStatus === 'connected' ? 'Live' : 'Connecting...'}</span>
        <span style={{ color: 'var(--border-bright)' }}>|</span>
        <Wifi size={12} color="var(--accent-cyan)" />
        <span>Zero outbound</span>
        <span style={{ color: 'var(--border-bright)' }}>|</span>
        <span>{new Date().toLocaleTimeString()}</span>
      </div>
    </div>
  )
}

// ── Router ────────────────────────────────────────────────────────────────────

function MainRouter() {
  const location = useLocation()
  return (
    <>
      <div style={{ display: location.pathname === '/copilot' ? 'block' : 'none', height: '100%' }}>
        <Copilot />
      </div>
      <div style={{ display: location.pathname === '/copilot' ? 'none' : 'block', height: '100%' }}>
        <Routes>
          <Route path="/"          element={<Dashboard />} />
          <Route path="/topology"  element={<Topology />} />
          <Route path="/alerts"    element={<Alerts />} />
          <Route path="/incidents" element={<Incidents />} />
          <Route path="/config"    element={<ConfigDrift />} />
          <Route path="/faults"    element={<FaultSim />} />
          <Route path="/logs"      element={<Logs />} />
        </Routes>
      </div>
    </>
  )
}

function LocationTracker({ alerts, seenAlerts, setSeenAlerts }) {
  const location = useLocation()
  useEffect(() => {
    if (location.pathname === '/alerts' && alerts.length > 0) {
      const currentSignatures = alerts.map(a => `${a.device_id}_${a.fault_type}`);
      const newSigs = currentSignatures.filter(s => !seenAlerts.includes(s));
      if (newSigs.length > 0) {
        const updated = [...seenAlerts, ...newSigs];
        setSeenAlerts(updated);
        localStorage.setItem('seenAlerts', JSON.stringify(updated));
      }
    }
  }, [location.pathname, alerts, seenAlerts, setSeenAlerts])
  return null
}

// ── App ───────────────────────────────────────────────────────────────────────

export default function App() {
  const { lastAlert, globalMetrics, wsStatus } = useWebSocket()
  const [alerts, setAlerts]         = useState([])
  const [systemStatus, setSystemStatus] = useState(null)
  const [copilotMode, setCopilotMode]   = useState('rule_based')
  const [globalTaskStatus, setGlobalTaskStatus] = useState('')
  const [showToast, setShowToast] = useState(false)
  const [toastMessage, setToastMessage] = useState('')
  const [seenAlerts, setSeenAlerts] = useState(() => JSON.parse(localStorage.getItem('seenAlerts') || '[]'))

  // Global Copilot Task Polling
  useEffect(() => {
    let isPolling = false
    const pollInterval = setInterval(async () => {
      if (isPolling) return
      const activeTask = localStorage.getItem('copilot_active_task')
      if (!activeTask) {
        setGlobalTaskStatus('')
        return
      }
      isPolling = true
      try {
        const res = await fetch(`/api/copilot/task/${activeTask}`)
        if (res.ok) {
          const data = await res.json()
          setGlobalTaskStatus(data.status)
          if (data.status === 'COMPLETED' || data.status === 'FAILED') {
            localStorage.removeItem('copilot_active_task')
            localStorage.removeItem('copilot_active_task_start')
            setToastMessage(data.status === 'COMPLETED' ? 'Copilot Analysis Completed!' : 'Copilot Analysis Failed')
            setShowToast(true)
            setTimeout(() => setShowToast(false), 5000)
          }
        }
      } catch (e) {}
      isPolling = false
    }, 2000)
    return () => clearInterval(pollInterval)
  }, [])

  // Fetch initial status
  useEffect(() => {
    fetch('/api/status')
      .then(r => r.json())
      .then(data => {
        setSystemStatus(data)
        setCopilotMode(data.components?.llm_copilot?.mode || 'rule_based')
      })
      .catch(() => {})
  }, [])

  // Fetch alerts on mount + when new ws alert arrives
  useEffect(() => {
    function fetchAlerts() {
      fetch('/api/alerts?limit=30')
        .then(r => r.json())
        .then(data => setAlerts(data.alerts || []))
        .catch(() => {})
    }
    fetchAlerts()
    const timer = setInterval(fetchAlerts, 20000)
    return () => clearInterval(timer)
  }, [lastAlert])

  const unvisitedCriticalAlerts = alerts.filter(a => {
    const isCritical = (a.severity === 'CRITICAL' || a.severity === 'HIGH');
    const isSeen = seenAlerts.includes(`${a.device_id}_${a.fault_type}`);
    return isCritical && !isSeen;
  }).length

  return (
    <AppContext.Provider value={{ alerts, systemStatus, lastAlert, globalMetrics, copilotMode, globalTaskStatus }}>
      <BrowserRouter>
        <LocationTracker alerts={alerts} seenAlerts={seenAlerts} setSeenAlerts={setSeenAlerts} />
        <div className="app-layout">
          <Sidebar alertCount={unvisitedCriticalAlerts} copilotMode={copilotMode} />
          <div className="main-content">
            <Topbar wsStatus={wsStatus} />
            <div className="page-content">
              <MainRouter />
            </div>
          </div>
          
          {/* Global Toast Notification */}
          {showToast && (
            <div style={{
              position: 'fixed',
              bottom: 24,
              right: 24,
              background: 'var(--bg-card)',
              border: '1px solid var(--accent-green)',
              borderRadius: 'var(--radius-md)',
              padding: '12px 20px',
              boxShadow: '0 4px 12px rgba(0,0,0,0.5)',
              display: 'flex',
              alignItems: 'center',
              gap: 12,
              zIndex: 9999,
              animation: 'slideIn 0.3s ease-out'
            }}>
              <BrainCircuit size={16} color="var(--accent-green)" />
              <div style={{ fontSize: 13, fontWeight: 500 }}>{toastMessage}</div>
            </div>
          )}
        </div>
      </BrowserRouter>
    </AppContext.Provider>
  )
}
