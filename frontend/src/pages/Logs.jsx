import React, { useState, useEffect } from 'react'
import { Database, Clock, Activity, Search, RefreshCw, Server } from 'lucide-react'

export default function Logs() {
  const [logs, setLogs] = useState([])
  const [loading, setLoading] = useState(true)
  const [limit, setLimit] = useState(100)
  const [searchTerm, setSearchTerm] = useState('')

  const fetchLogs = async () => {
    setLoading(true)
    try {
      const res = await fetch(`/api/logs?limit=${limit}`)
      if (!res.ok) throw new Error("Failed to fetch logs")
      const data = await res.json()
      setLogs(data.logs)
    } catch (err) {
      console.error(err)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchLogs()
    // Poll every 10 seconds for new logs
    const interval = setInterval(fetchLogs, 10000)
    return () => clearInterval(interval)
  }, [limit])

  const filteredLogs = logs.filter(log => 
    log.endpoint.toLowerCase().includes(searchTerm.toLowerCase()) || 
    log.method.toLowerCase().includes(searchTerm.toLowerCase())
  )

  const getMethodColor = (method) => {
    switch (method.toUpperCase()) {
      case 'GET': return 'var(--accent-cyan)'
      case 'POST': return 'var(--accent-green)'
      case 'DELETE': return 'var(--accent-red)'
      case 'PUT': return 'var(--accent-yellow)'
      default: return 'var(--text-secondary)'
    }
  }

  const getStatusColor = (status) => {
    if (status >= 200 && status < 300) return 'var(--accent-green)'
    if (status >= 400 && status < 500) return 'var(--accent-yellow)'
    if (status >= 500) return 'var(--accent-red)'
    return 'var(--text-secondary)'
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16, height: 'calc(100vh - 100px)' }}>
      <div className="card-header" style={{ background: 'var(--bg-card)', padding: '16px 20px', borderRadius: 'var(--radius-lg)', border: '1px solid var(--border)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <h2 style={{ fontSize: 18, fontWeight: 600, display: 'flex', alignItems: 'center', gap: 8 }}>
              <Database size={18} color="var(--accent-cyan)" />
              System Audit Logs
            </h2>
            <p style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 4 }}>
              Real-time feed of all API requests and system events stored in SQLite.
            </p>
          </div>
          <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
            <div style={{ position: 'relative' }}>
              <Search size={14} style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)' }} />
              <input
                className="input"
                style={{ paddingLeft: 30, width: 200 }}
                placeholder="Search endpoints..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
            </div>
            <select className="input" value={limit} onChange={(e) => setLimit(Number(e.target.value))} style={{ width: 100 }}>
              <option value={100}>Last 100</option>
              <option value={500}>Last 500</option>
              <option value={1000}>Last 1000</option>
            </select>
            <button className="btn btn-ghost" onClick={fetchLogs} disabled={loading}>
              <RefreshCw size={14} className={loading ? 'spin' : ''} />
            </button>
          </div>
        </div>
      </div>

      <div className="card" style={{ flex: 1, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
        <div style={{ flex: 1, overflowY: 'auto', padding: '0' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <thead style={{ position: 'sticky', top: 0, background: 'var(--bg-lighter)', zIndex: 1, borderBottom: '1px solid var(--border)' }}>
              <tr>
                <th style={{ padding: '12px 16px', textAlign: 'left', fontWeight: 600, color: 'var(--text-secondary)' }}>ID</th>
                <th style={{ padding: '12px 16px', textAlign: 'left', fontWeight: 600, color: 'var(--text-secondary)' }}>Timestamp</th>
                <th style={{ padding: '12px 16px', textAlign: 'left', fontWeight: 600, color: 'var(--text-secondary)' }}>Method</th>
                <th style={{ padding: '12px 16px', textAlign: 'left', fontWeight: 600, color: 'var(--text-secondary)' }}>Endpoint</th>
                <th style={{ padding: '12px 16px', textAlign: 'left', fontWeight: 600, color: 'var(--text-secondary)' }}>Status</th>
                <th style={{ padding: '12px 16px', textAlign: 'left', fontWeight: 600, color: 'var(--text-secondary)' }}>Time (ms)</th>
                <th style={{ padding: '12px 16px', textAlign: 'left', fontWeight: 600, color: 'var(--text-secondary)' }}>Client IP</th>
              </tr>
            </thead>
            <tbody>
              {filteredLogs.length === 0 ? (
                <tr>
                  <td colSpan="7" style={{ padding: '30px', textAlign: 'center', color: 'var(--text-muted)' }}>
                    {loading ? 'Loading logs...' : 'No logs found.'}
                  </td>
                </tr>
              ) : (
                filteredLogs.map((log) => (
                  <tr key={log.id} style={{ borderBottom: '1px solid var(--border)', transition: 'background 0.2s' }}>
                    <td style={{ padding: '12px 16px', color: 'var(--text-muted)' }}>#{log.id}</td>
                    <td style={{ padding: '12px 16px', display: 'flex', alignItems: 'center', gap: 6, color: 'var(--text-secondary)' }}>
                      <Clock size={12} />
                      {new Date(log.timestamp).toLocaleTimeString()}
                    </td>
                    <td style={{ padding: '12px 16px' }}>
                      <span style={{ 
                        padding: '4px 8px', 
                        borderRadius: 'var(--radius-sm)', 
                        background: 'rgba(255,255,255,0.05)',
                        border: `1px solid ${getMethodColor(log.method)}`,
                        color: getMethodColor(log.method),
                        fontSize: 11,
                        fontWeight: 600
                      }}>
                        {log.method}
                      </span>
                    </td>
                    <td style={{ padding: '12px 16px', fontFamily: 'var(--font-mono)' }}>{log.endpoint}</td>
                    <td style={{ padding: '12px 16px' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6, color: getStatusColor(log.status_code) }}>
                        <div style={{ width: 8, height: 8, borderRadius: '50%', background: getStatusColor(log.status_code) }} />
                        {log.status_code}
                      </div>
                    </td>
                    <td style={{ padding: '12px 16px', color: 'var(--text-secondary)' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                        <Activity size={12} color={log.process_time_ms > 1000 ? 'var(--accent-red)' : 'var(--accent-cyan)'} />
                        {log.process_time_ms.toFixed(1)}
                      </div>
                    </td>
                    <td style={{ padding: '12px 16px', color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: 6 }}>
                      <Server size={12} />
                      {log.client_ip}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
