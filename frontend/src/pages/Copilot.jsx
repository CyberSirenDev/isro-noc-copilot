import React, { useState, useEffect, useRef, useMemo } from 'react'
import { BrainCircuit, Send, Clock, AlertTriangle, CheckCircle, Zap } from 'lucide-react'
import { useLocation } from 'react-router-dom'
import { useApp } from '../App.jsx'

// Dynamic queries generated inside component

function CopilotResponse({ response }) {
  if (!response) return null
  const r = response.copilot_response || response.answer || response
  const timedOut = response.timed_out

  const getModelLabel = (src) => {
    if (!src) return 'Rule-Based Copilot'
    if (src.includes('ctransformers')) return 'Mistral 7B · ctransformers · Local'
    if (src.includes('llama_cpp')) return 'Mistral 7B · llama_cpp · Local'
    if (src.includes('mistral_7b')) return 'Mistral 7B GGUF · Local Inference'
    if (src.includes('investigator')) return 'Autonomous Investigator · Agentic'
    if (src.includes('timeout')) return 'Rule-Based (LLM timeout — CPU too slow)'
    return 'Rule-Based Copilot'
  }

  if (typeof r === 'string') {
    return (
      <div className="copilot-response">
        {timedOut && (
          <div style={{ display:'flex', alignItems:'center', gap:6, padding:'5px 10px', background:'rgba(245,158,11,0.08)', border:'1px solid rgba(245,158,11,0.2)', borderRadius:'var(--radius-sm)', fontSize:11, color:'var(--accent-yellow)', marginBottom:8 }}>
            <Zap size={10} /> LLM timed out — showing rule-based answer
          </div>
        )}
        <div style={{ lineHeight: 1.7 }}>{r}</div>
      </div>
    )
  }

  // Structured response
  return (
    <div className="copilot-response">
      {timedOut && (
        <div style={{ display:'flex', alignItems:'center', gap:6, padding:'5px 10px', background:'rgba(245,158,11,0.08)', border:'1px solid rgba(245,158,11,0.2)', borderRadius:'var(--radius-sm)', fontSize:11, color:'var(--accent-yellow)', marginBottom:8 }}>
          <Zap size={10} /> LLM timed out on CPU — showing rule-based fallback
        </div>
      )}
      {/* Header */}
      <div style={{ display:'flex', alignItems:'center', justifyContent:'space-between', flexWrap:'wrap', gap: 8 }}>
        <div style={{ fontSize: 13, fontWeight: 700 }}>
          {r.predicted_issue || r.fault_type || (r.answer ? 'Operator Query Response' : 'Analysis Complete')}
        </div>
        <div style={{ display:'flex', gap: 8, alignItems:'center' }}>
          {r.urgency && (
            <span className={`badge badge-${(r.urgency||'low').toLowerCase()}`}>{r.urgency}</span>
          )}
          {r.confidence_score !== undefined && (
            <div className="confidence-display">
              <span className="confidence-pct">{Math.round(r.confidence_score*100)}%</span>
              <span style={{fontSize:11,color:'var(--text-muted)'}}>confidence</span>
            </div>
          )}
          {r.confidence !== undefined && (
            <div className="confidence-display">
              <span className="confidence-pct">{Math.round(r.confidence*100)}%</span>
              <span style={{fontSize:11,color:'var(--text-muted)'}}>confidence</span>
            </div>
          )}
        </div>
      </div>

      {/* Free-form Answer */}
      {r.answer && (
        <div style={{ lineHeight: 1.7, marginTop: 12, marginBottom: 12, fontSize: 13 }}>
          {r.answer.split('\n').map((line, i) => (
            <React.Fragment key={i}>
              {line}
              <br />
            </React.Fragment>
          ))}
        </div>
      )}

      {/* TTI */}
      {r.estimated_tti && (
        <div style={{ display:'flex', alignItems:'center', gap: 6, padding:'6px 10px', background:'rgba(245,158,11,0.08)', border:'1px solid rgba(245,158,11,0.2)', borderRadius:'var(--radius-sm)' }}>
          <Clock size={12} color="var(--accent-yellow)" />
          <span style={{ fontSize: 12, fontWeight: 600, color: 'var(--accent-yellow)' }}>
            Estimated Time-to-Impact: {r.estimated_tti}
          </span>
        </div>
      )}

      {/* Root cause */}
      {r.root_cause_hypothesis && (
        <div>
          <h4>Root Cause Hypothesis</h4>
          <p style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 4, lineHeight: 1.6 }}>
            {r.root_cause_hypothesis}
          </p>
        </div>
      )}

      {/* Affected scope */}
      {r.affected_scope && r.affected_scope.length > 0 && (
        <div>
          <h4>Affected Scope</h4>
          <div style={{ display:'flex', gap: 6, flexWrap:'wrap', marginTop: 4 }}>
            {r.affected_scope.map((s, i) => (
              <span key={i} style={{ padding:'2px 8px', background:'rgba(59,130,246,0.1)', border:'1px solid rgba(59,130,246,0.2)', borderRadius: 20, fontSize: 11, fontFamily:'var(--font-mono)', color:'var(--accent-cyan)' }}>
                {s}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Actions */}
      {r.recommended_actions && r.recommended_actions.length > 0 && (
        <div>
          <h4>Recommended Actions</h4>
          <div className="actions-list" style={{ marginTop: 6 }}>
            {r.recommended_actions.map((action, i) => (
              <div key={i} className="action-step">
                <span className="step-num">{i+1}</span>
                <span style={{ fontSize: 12, lineHeight: 1.5 }}>{action}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Evidence */}
      {r.supporting_evidence && r.supporting_evidence.length > 0 && (
        <div>
          <h4>Supporting Evidence</h4>
          <div style={{ display:'flex', flexWrap:'wrap', gap: 4, marginTop: 4 }}>
            {r.supporting_evidence.map((s, i) => (
              <span key={i} style={{ padding:'2px 8px', background:'rgba(99,130,201,0.08)', border:'1px solid var(--border)', borderRadius: 4, fontSize: 10, fontFamily:'var(--font-mono)', color:'var(--text-secondary)' }}>
                {s}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Mode */}
      <div style={{ display:'flex', alignItems:'center', gap: 6, fontSize: 10, color:'var(--text-muted)', paddingTop: 4, borderTop:'1px solid var(--border)' }}>
        <BrainCircuit size={10} />
        {getModelLabel(r.model_source || r.mode)}
        {' '}· Air-Gapped ✓ · No external calls
      </div>
    </div>
  )
}

export default function Copilot() {
  const { alerts, copilotMode, globalTaskStatus } = useApp()
  const location = useLocation()

  // Fetch topology for fallback device
  const [defaultDevice, setDefaultDevice] = useState('network')
  useEffect(() => {
    fetch('/api/topology')
      .then(res => res.json())
      .then(data => {
        if (data.nodes && data.nodes.length > 0) {
          setDefaultDevice(data.nodes[0].id)
        }
      })
      .catch(() => {})
  }, [])

  // Generate dynamic queries based on active alerts or topology
  const quickQueries = useMemo(() => {
    const activeAlerts = alerts.filter(a => a.fault_type !== 'NORMAL')
    const primaryTarget = activeAlerts.length > 0 ? activeAlerts[0].device_id : defaultDevice
    
    return [
      "What is likely to fail next and when?",
      activeAlerts.length > 0 
        ? `Why is ${primaryTarget} at elevated risk?` 
        : `Is there any hidden risk on ${primaryTarget} right now?`,
      "What corrective action should I take for the current congestion?",
      activeAlerts.length > 0 
        ? `Explain the ${activeAlerts[0].fault_type.replace(/_/g, ' ')} alert on ${primaryTarget}`
        : "Are all BGP peerings stable?",
      "What are the steps to fix an MPLS underlay failure?",
      `Which services will be affected if ${primaryTarget} fails?`,
    ]
  }, [alerts, defaultDevice])
  
  // Use localStorage to persist session id across navigation
  const getInitialSession = () => {
    const saved = localStorage.getItem('copilot_session_id')
    if (saved) return saved
    const newId = `SESSION-${Math.random().toString(36).substring(2,10).toUpperCase()}`
    localStorage.setItem('copilot_session_id', newId)
    return newId
  }
  
  const [sessionId, setSessionId] = useState(getInitialSession())
  
  // Re-compute initial message dynamically based on copilotMode
  const initialMessage = useMemo(() => ({
    role: 'system',
    content: null,
    structured: {
      predicted_issue: 'NOC Copilot Ready',
      root_cause_hypothesis: 'I am your air-gapped AI assistant for MPLS/SD-WAN network operations. I can predict failures, explain alerts, and provide step-by-step remediation guidance. All inference is local — zero external network dependency.',
      recommended_actions: [
        'Ask me: "What is likely to fail next and when?"',
        'Click any predictive alert to get an instant analysis',
        'Use quick queries below for common NOC tasks',
      ],
      urgency: 'LOW',
      model_source: copilotMode === 'llm' ? 'mistral_7b' : 'rule_based_copilot',
    }
  }), [copilotMode])

  const [messages, setMessages] = useState([initialMessage])

  // Update the first message if it's the initial message and mode changes
  useEffect(() => {
    setMessages(prev => {
      if (prev.length === 1 && prev[0].role === 'system') {
        return [initialMessage]
      }
      return prev
    })
  }, [initialMessage])
  
  const [input, setInput]   = useState('')
  const [loading, setLoading] = useState(false)
  const [taskStatus, setTaskStatus] = useState('')
  const [elapsed, setElapsed] = useState(0)
  const [historyLoaded, setHistoryLoaded] = useState(false)
  const [showHistoryModal, setShowHistoryModal] = useState(false)
  const [sessionsList, setSessionsList] = useState([])
  const bottomRef = useRef(null)
  const elapsedRef = useRef(null)
  
  const loadHistory = () => {
    if (!sessionId) return
    setHistoryLoaded(false)
    fetch(`/api/copilot/history/${sessionId}`)
      .then(res => res.json())
      .then(data => {
        if (data && data.messages && data.messages.length > 0) {
          const safeParse = (str) => {
            if (typeof str !== 'string' || !str.startsWith('{')) return str;
            try { return JSON.parse(str); } catch (e) { return str; }
          };
          const formatted = data.messages.map(m => ({
            role: m.role,
            content: m.role === 'user' ? m.content : undefined,
            response: m.role === 'assistant' ? safeParse(m.content) : undefined
          }))
          setMessages([initialMessage, ...formatted])
        } else {
          setMessages([initialMessage])
        }
      })
      .catch(e => console.error(e))
      .finally(() => setHistoryLoaded(true))
  }

  // Load history on mount
  useEffect(() => {
    loadHistory()
  }, [sessionId])
  
  // Sync with globalTaskStatus
  useEffect(() => {
    const activeTask = localStorage.getItem('copilot_active_task')
    
    // Always trigger loadHistory on completion, even if App.jsx already deleted activeTask
    if (globalTaskStatus === 'COMPLETED' || globalTaskStatus === 'FAILED') {
      setLoading(false)
      setTaskStatus('')
      loadHistory()
    } else if (activeTask && globalTaskStatus) {
      setLoading(true)
      setTaskStatus(globalTaskStatus)
    } else if (!activeTask) {
      setLoading(false)
      setTaskStatus('')
    }
  }, [globalTaskStatus])

  // Check for pending cross-page explain request
  useEffect(() => {
    if (location.pathname === '/copilot') {
      const pending = localStorage.getItem('pending_explain_alert')
      if (pending) {
        try {
          const alertObj = JSON.parse(pending)
          localStorage.removeItem('pending_explain_alert')
          // Give the UI a tiny moment to render the history before injecting
          setTimeout(() => explainAlert(alertObj), 100)
        } catch (e) {}
      }
    }
  }, [location.pathname])

  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages])

  // Elapsed time counter while loading
  useEffect(() => {
    if (loading) {
      const startTime = parseInt(localStorage.getItem('copilot_active_task_start') || Date.now().toString())
      setElapsed(Math.floor((Date.now() - startTime) / 1000))
      
      elapsedRef.current = setInterval(() => {
        setElapsed(Math.floor((Date.now() - startTime) / 1000))
      }, 1000)
    } else {
      clearInterval(elapsedRef.current)
    }
    return () => clearInterval(elapsedRef.current)
  }, [loading])

  const send = async (query) => {
    if (!query.trim()) return
    const q = query.trim()
    setInput('')
    
    // Optimistically update UI so the user sees it immediately
    setMessages(prev => [...prev, { role: 'user', content: q }])
    
    setLoading(true)
    setTaskStatus('QUEUED')

    try {
      const r = await fetch('/api/copilot/query', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: q, session_id: sessionId }),
      })
      const initData = await r.json()
      
      if (initData.status === 'QUEUED' && initData.task_id) {
        localStorage.setItem('copilot_active_task', initData.task_id)
        localStorage.setItem('copilot_active_task_start', Date.now().toString())
        setLoading(true)
        setTaskStatus('QUEUED')
      } else {
        // Fallback for immediate responses
        setMessages(prev => [...prev, { role: 'system', response: initData }])
        setLoading(false)
        setTaskStatus('')
      }
    } catch {
      setMessages(prev => [...prev, {
        role: 'system',
        content: 'Failed to reach backend. Ensure the FastAPI server is running on port 8000.'
      }])
      setLoading(false)
      setTaskStatus('')
    }
  }

  const explainAlert = async (alert) => {
    setMessages(prev => [...prev, { role: 'user', content: `Explain this alert: ${alert.fault_type} on ${alert.device_id} (confidence: ${Math.round(alert.confidence*100)}%)` }])
    setLoading(true)
    try {
      const r = await fetch('/api/copilot/explain', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ prediction: alert }),
      })
      const data = await r.json()
      setMessages(prev => [...prev, { role: 'system', response: data }])
    } catch {}
    finally { setLoading(false) }
  }

  return (
    <div style={{ display:'flex', gap: 16, height: 'calc(100vh - 100px)' }}>
      {/* Chat Panel */}
      <div className="card" style={{ flex: 1, display:'flex', flexDirection:'column', overflow:'hidden' }}>
        <div className="card-header">
          <span className="card-title">
            <BrainCircuit size={14} />
            NOC Copilot Chat
          </span>
          <div style={{ display:'flex', gap: 10, alignItems:'center' }}>
            <span style={{ fontSize: 11, color: copilotMode === 'llm' ? 'var(--accent-green)' : 'var(--accent-yellow)' }}>
              {copilotMode === 'llm' ? '🟢 Mistral 7B Active' : '🟡 Rule-Based Mode'}
            </span>
            <button 
              className="btn btn-outline" 
              style={{ fontSize: 11, padding: '2px 8px' }}
              onClick={async () => {
                const res = await fetch('/api/copilot/sessions')
                const data = await res.json()
                setSessionsList(data)
                setShowHistoryModal(true)
              }}
            >
              History
            </button>
            <button 
              className="btn btn-outline" 
              style={{ fontSize: 11, padding: '2px 8px' }}
              onClick={() => {
                const newId = `SESSION-${Math.random().toString(36).substring(2,10).toUpperCase()}`
                localStorage.setItem('copilot_session_id', newId)
                setSessionId(newId)
                setMessages([initialMessage])
              }}
            >
              New Chat
            </button>
          </div>
        </div>

        {/* Messages */}
        <div className="chat-messages" style={{ flex: 1, overflowY:'auto' }}>
          {messages.map((msg, i) => (
            <div key={i} className={`msg msg-${msg.role}`}>
              {msg.role === 'user' ? (
                <div className="msg-bubble">{msg.content}</div>
              ) : msg.response ? (
                <CopilotResponse response={msg.response} />
              ) : msg.structured ? (
                <CopilotResponse response={{ copilot_response: msg.structured }} />
              ) : (
                <div className="msg-bubble" style={{ background:'var(--bg-card)', border:'1px solid var(--border)' }}>
                  {msg.content}
                </div>
              )}
              <div className="msg-meta">{msg.role === 'user' ? 'You' : 'NOC Copilot'} · {new Date().toLocaleTimeString()}</div>
            </div>
          ))}
          {loading && (
            <div className="msg msg-system">
              <div className="msg-bubble" style={{ display:'flex', alignItems:'center', gap: 10 }}>
                <div className="spinner" style={{ width:16, height:16 }} />
                <div style={{ display:'flex', flexDirection:'column', gap:2 }}>
                  <span style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
                    {taskStatus ? `Background Task: ${taskStatus.replace('_', ' ')}` : 'Analyzing network state...'}
                  </span>
                  <span style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily:'var(--font-mono)' }}>
                    {elapsed}s elapsed — running independently
                  </span>
                </div>
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        {/* Input */}
        <div className="chat-input-row">
          <input
            className="input"
            placeholder="Ask anything about your network..."
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && !e.shiftKey && send(input)}
            disabled={loading}
          />
          <button className="btn btn-primary" onClick={() => send(input)} disabled={loading || !input.trim()}>
            <Send size={13} />
          </button>
        </div>
      </div>

      {/* Right Panel */}
      <div style={{ width: 280, display:'flex', flexDirection:'column', gap: 16, overflow: 'hidden' }}>
        {/* Quick Queries */}
        <div className="card">
          <div className="card-header">
            <span className="card-title" style={{ fontSize: 12 }}>⚡ Quick Queries</span>
          </div>
          <div style={{ padding: '8px 10px', display:'flex', flexDirection:'column', gap: 4 }}>
            {quickQueries.map((q, i) => (
              <button key={i} className="btn btn-ghost" style={{ fontSize: 11, textAlign:'left', justifyContent:'flex-start', padding:'6px 10px', height:'auto', lineHeight: 1.4, whiteSpace:'normal' }}
                onClick={() => send(q)} disabled={loading}>
                {q}
              </button>
            ))}
          </div>
        </div>

        {/* Active Alerts (click to explain) */}
        <div className="card" style={{ flex: 1, display:'flex', flexDirection:'column', overflow:'hidden' }}>
          <div className="card-header">
            <span className="card-title" style={{ fontSize: 12 }}><AlertTriangle size={12} /> Active Alerts</span>
            <span style={{ fontSize: 10, color: 'var(--text-muted)' }}>Click to explain</span>
          </div>
          <div style={{ flex: 1, overflowY:'auto' }}>
            {alerts.filter(a => a.fault_type !== 'NORMAL').slice(0, 8).map((a, i) => {
              const cls = `badge-${(a.severity||'low').toLowerCase()}`
              return (
                <div key={i} className="alert-item" style={{ cursor:'pointer' }}
                  onClick={() => explainAlert(a)}>
                  <div className="alert-header">
                    <span className="alert-title" style={{ fontSize: 11 }}>{a.fault_type?.replace(/_/g,' ')}</span>
                    <span className={`badge ${cls}`} style={{ fontSize: 9 }}>{a.severity}</span>
                  </div>
                  <div style={{ fontSize: 10, fontFamily:'var(--font-mono)', color:'var(--accent-cyan)' }}>
                    {a.device_id}
                    {a.tti_minutes && <span style={{ color:'var(--accent-yellow)', marginLeft:8 }}>TTI: {a.tti_minutes}m</span>}
                  </div>
                </div>
              )
            })}
            {alerts.filter(a => a.fault_type !== 'NORMAL').length === 0 && (
              <div style={{ padding: 16, textAlign:'center', fontSize: 11, color: 'var(--text-muted)' }}>
                <CheckCircle size={20} color="var(--accent-green)" style={{ marginBottom: 6, display:'block', margin:'0 auto 6px' }} />
                No active alerts
              </div>
            )}
          </div>
        </div>
      </div>
      
      {showHistoryModal && (
        <div style={{
          position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
          background: 'rgba(0,0,0,0.5)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 9999
        }}>
          <div className="card" style={{ width: 400, maxHeight: '80vh', display: 'flex', flexDirection: 'column' }}>
            <div className="card-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ fontWeight: 600 }}>Chat History</span>
              <button className="btn" style={{ padding: '2px 8px', fontSize: 11 }} onClick={() => setShowHistoryModal(false)}>Close</button>
            </div>
            <div style={{ padding: 16, overflowY: 'auto', flex: 1, display: 'flex', flexDirection: 'column', gap: 8 }}>
              {sessionsList.length === 0 ? (
                <div style={{ fontSize: 13, color: 'var(--text-muted)' }}>No past conversations found.</div>
              ) : (
                sessionsList.map(s => (
                  <div 
                    key={s.session_id} 
                    style={{ 
                      padding: 12, 
                      borderRadius: 'var(--radius-md)', 
                      background: s.session_id === sessionId ? 'rgba(59,130,246,0.1)' : 'var(--bg-card)', 
                      border: s.session_id === sessionId ? '1px solid var(--accent-blue)' : '1px solid var(--border)',
                      cursor: 'pointer' 
                    }}
                    onClick={() => {
                      localStorage.setItem('copilot_session_id', s.session_id)
                      setSessionId(s.session_id)
                      setShowHistoryModal(false)
                    }}
                  >
                    <div style={{ fontSize: 13, fontWeight: 500, color: 'var(--text-primary)' }}>{s.session_id}</div>
                    <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4 }}>
                      {new Date(s.created_at).toLocaleString()} • {s.msg_count} messages
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
