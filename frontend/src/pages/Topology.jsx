import React, { useState, useEffect, useRef, useCallback } from 'react'
import * as d3 from 'd3'
import { useApp } from '../App.jsx'

// ── Constants ──────────────────────────────────────────────────────────────────

const ROLE_COLORS = {
  CE:       '#06b6d4',
  'HUB-PE': '#3b82f6',
  P:        '#a855f7',
  'DC-PE':  '#f59e0b',
  PE:       '#22c55e',
}
const ROLE_ICONS = { CE: '🖥', 'HUB-PE': '🔀', P: '⚡', 'DC-PE': '🏢', PE: '🔗' }
const ROLES      = ['CE', 'PE', 'HUB-PE', 'P', 'DC-PE']
const SITES      = ['BRANCH-1', 'BRANCH-2', 'BRANCH-3', 'HUB', 'DC', 'CUSTOM']

const EDIT_ACTIONS = { NONE: 'none', ADD_NODE: 'add_node', ADD_LINK: 'add_link', DELETE: 'delete' }

function uid() { return Math.random().toString(36).slice(2, 9) }

// ── Node Property Editor panel ─────────────────────────────────────────────────

function NodeEditor({ node, onSave, onDelete, onClose }) {
  const [form, setForm] = useState({ ...node })
  const set = (k, v) => setForm(f => ({ ...f, [k]: v }))

  return (
    <div style={{
      position: 'absolute', top: 12, right: 12, width: 260, zIndex: 20,
      background: 'var(--bg-card)', border: '1px solid var(--border)',
      borderRadius: 'var(--radius)', padding: 16, display: 'flex', flexDirection: 'column', gap: 10,
      boxShadow: '0 8px 32px rgba(0,0,0,0.4)',
    }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span style={{ fontSize: 12, fontWeight: 700, color: 'var(--text-primary)' }}>✏️ Edit Node</span>
        <button className="btn btn-ghost btn-sm" style={{ padding: '2px 6px' }} onClick={onClose}>✕</button>
      </div>

      {[
        { label: 'Hostname / ID', key: 'id', disabled: true },
        { label: 'Loopback IP', key: 'loopback_ip' },
        { label: 'BGP ASN', key: 'bgp_asn', type: 'number' },
      ].map(({ label, key, type, disabled }) => (
        <div key={key}>
          <div style={{ fontSize: 10, color: 'var(--text-muted)', marginBottom: 3 }}>{label}</div>
          <input
            className="input"
            style={{ fontSize: 11, height: 30 }}
            type={type || 'text'}
            value={form[key] || ''}
            disabled={disabled}
            onChange={e => set(key, type === 'number' ? +e.target.value : e.target.value)}
          />
        </div>
      ))}

      <div>
        <div style={{ fontSize: 10, color: 'var(--text-muted)', marginBottom: 3 }}>Role</div>
        <select className="input" style={{ fontSize: 11, height: 30 }}
          value={form.role} onChange={e => set('role', e.target.value)}>
          {ROLES.map(r => <option key={r} value={r}>{r}</option>)}
        </select>
      </div>

      <div>
        <div style={{ fontSize: 10, color: 'var(--text-muted)', marginBottom: 3 }}>Site</div>
        <select className="input" style={{ fontSize: 11, height: 30 }}
          value={form.site} onChange={e => set('site', e.target.value)}>
          {SITES.map(s => <option key={s} value={s}>{s}</option>)}
        </select>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <input type="checkbox" id="sdwan-toggle" checked={!!form.sdwan_enabled}
          onChange={e => set('sdwan_enabled', e.target.checked)} />
        <label htmlFor="sdwan-toggle" style={{ fontSize: 11, color: 'var(--text-secondary)' }}>SD-WAN Enabled</label>
      </div>

      <div style={{ display: 'flex', gap: 6 }}>
        <button className="btn btn-primary" style={{ flex: 1, fontSize: 11 }}
          onClick={() => onSave(form)}>💾 Save</button>
        <button className="btn btn-ghost" style={{ fontSize: 11, color: 'var(--severity-critical)' }}
          onClick={() => onDelete(node.id)}>🗑 Delete</button>
      </div>
    </div>
  )
}

// ── Add Node Form ──────────────────────────────────────────────────────────────

function AddNodeForm({ onAdd, onClose }) {
  const [form, setForm] = useState({
    hostname: '', role: 'CE', site: 'BRANCH-1',
    loopback_ip: '10.1.99.1', bgp_asn: 65000, sdwan_enabled: false,
  })
  const set = (k, v) => setForm(f => ({ ...f, [k]: v }))

  const handleAdd = () => {
    if (!form.hostname.trim()) return
    onAdd({
      id: form.hostname.trim().toLowerCase().replace(/\s+/g, '-'),
      label: form.hostname.trim(),
      role: form.role,
      site: form.site,
      loopback_ip: form.loopback_ip,
      bgp_asn: form.bgp_asn,
      sdwan_enabled: form.sdwan_enabled,
      group: form.site,
    })
    onClose()
  }

  return (
    <div style={{
      position: 'absolute', top: 12, right: 12, width: 260, zIndex: 20,
      background: 'var(--bg-card)', border: '1px solid var(--accent-cyan)',
      borderRadius: 'var(--radius)', padding: 16, display: 'flex', flexDirection: 'column', gap: 10,
      boxShadow: '0 8px 32px rgba(6,182,212,0.15)',
    }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span style={{ fontSize: 12, fontWeight: 700, color: 'var(--accent-cyan)' }}>➕ Add New Device</span>
        <button className="btn btn-ghost btn-sm" style={{ padding: '2px 6px' }} onClick={onClose}>✕</button>
      </div>

      {[
        { label: 'Hostname *', key: 'hostname', placeholder: 'e.g. br4-ce01' },
        { label: 'Loopback IP', key: 'loopback_ip', placeholder: '10.1.x.1' },
        { label: 'BGP ASN', key: 'bgp_asn', type: 'number' },
      ].map(({ label, key, type, placeholder }) => (
        <div key={key}>
          <div style={{ fontSize: 10, color: 'var(--text-muted)', marginBottom: 3 }}>{label}</div>
          <input
            className="input"
            style={{ fontSize: 11, height: 30 }}
            type={type || 'text'}
            placeholder={placeholder}
            value={form[key]}
            onChange={e => set(key, type === 'number' ? +e.target.value : e.target.value)}
          />
        </div>
      ))}

      {[
        { label: 'Role', key: 'role', options: ROLES },
        { label: 'Site', key: 'site', options: SITES },
      ].map(({ label, key, options }) => (
        <div key={key}>
          <div style={{ fontSize: 10, color: 'var(--text-muted)', marginBottom: 3 }}>{label}</div>
          <select className="input" style={{ fontSize: 11, height: 30 }}
            value={form[key]} onChange={e => set(key, e.target.value)}>
            {options.map(o => <option key={o} value={o}>{o}</option>)}
          </select>
        </div>
      ))}

      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <input type="checkbox" id="sdwan-add" checked={form.sdwan_enabled}
          onChange={e => set('sdwan_enabled', e.target.checked)} />
        <label htmlFor="sdwan-add" style={{ fontSize: 11, color: 'var(--text-secondary)' }}>SD-WAN Enabled</label>
      </div>

      <button className="btn btn-primary" style={{ fontSize: 11 }}
        onClick={handleAdd} disabled={!form.hostname.trim()}>
        ➕ Add Device
      </button>
    </div>
  )
}

// ── Add Link Form ──────────────────────────────────────────────────────────────

function AddLinkBanner({ srcNode, onCancel }) {
  return (
    <div style={{
      position: 'absolute', top: 12, left: '50%', transform: 'translateX(-50%)',
      zIndex: 20, background: 'rgba(59,130,246,0.15)', border: '1px solid rgba(59,130,246,0.4)',
      borderRadius: 'var(--radius)', padding: '8px 16px',
      display: 'flex', alignItems: 'center', gap: 12, fontSize: 12,
    }}>
      <span style={{ color: 'var(--accent-cyan)' }}>🔗</span>
      <span style={{ color: 'var(--text-secondary)' }}>
        {srcNode
          ? <><strong style={{ color: 'var(--accent-cyan)' }}>{srcNode.id}</strong> selected — click destination node</>
          : 'Click the SOURCE node to start a link'}
      </span>
      <button className="btn btn-ghost btn-sm" onClick={onCancel}>Cancel</button>
    </div>
  )
}

// ── Link Form Popup ────────────────────────────────────────────────────────────

function LinkForm({ src, dst, onConfirm, onCancel }) {
  const [bw, setBw]       = useState(100)
  const [mpls, setMpls]   = useState(true)
  const [ltype, setLtype] = useState('fiber')
  return (
    <div style={{
      position: 'absolute', top: '30%', left: '50%', transform: 'translate(-50%,-50%)',
      zIndex: 30, background: 'var(--bg-card)', border: '1px solid var(--accent-cyan)',
      borderRadius: 'var(--radius)', padding: 20, width: 240,
      boxShadow: '0 8px 32px rgba(6,182,212,0.2)',
    }}>
      <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--accent-cyan)', marginBottom: 12 }}>
        🔗 Link: {src.id} → {dst.id}
      </div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        <div>
          <div style={{ fontSize: 10, color: 'var(--text-muted)', marginBottom: 3 }}>Bandwidth (Mbps)</div>
          <input className="input" style={{ fontSize: 11, height: 30 }} type="number"
            value={bw} onChange={e => setBw(+e.target.value)} />
        </div>
        <div>
          <div style={{ fontSize: 10, color: 'var(--text-muted)', marginBottom: 3 }}>Link Type</div>
          <select className="input" style={{ fontSize: 11, height: 30 }}
            value={ltype} onChange={e => setLtype(e.target.value)}>
            {['fiber', 'wireless', 'mpls-te'].map(t => <option key={t}>{t}</option>)}
          </select>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <input type="checkbox" id="mpls-link" checked={mpls} onChange={e => setMpls(e.target.checked)} />
          <label htmlFor="mpls-link" style={{ fontSize: 11, color: 'var(--text-secondary)' }}>MPLS Enabled</label>
        </div>
        <div style={{ display: 'flex', gap: 6, marginTop: 4 }}>
          <button className="btn btn-primary" style={{ flex: 1, fontSize: 11 }}
            onClick={() => onConfirm({ bandwidth_mbps: bw, mpls_enabled: mpls, type: ltype })}>
            Add Link
          </button>
          <button className="btn btn-ghost" style={{ fontSize: 11 }} onClick={onCancel}>Cancel</button>
        </div>
      </div>
    </div>
  )
}

// ── Main Topology Component ────────────────────────────────────────────────────

export default function Topology() {
  const svgRef = useRef(null)
  const simRef = useRef(null)
  const gRef   = useRef(null)   // main group for zoom

  const { alerts, globalMetrics } = useApp()
  const [topology, setTopology]   = useState(null)
  const [selected, setSelected]   = useState(null)
  const [selectedImpact, setSelectedImpact] = useState(null)
  const [renderError, setRenderError] = useState(null)

  // Edit mode state
  const [editMode, setEditMode]   = useState(false)
  const [action, setAction]       = useState(EDIT_ACTIONS.NONE)
  const [editingNode, setEditingNode] = useState(null)
  const [addingNode, setAddingNode]   = useState(false)
  const [linkSrc, setLinkSrc]         = useState(null)
  const [pendingLink, setPendingLink] = useState(null)   // {src, dst} waiting for LinkForm
  const [saveMsg, setSaveMsg]     = useState('')

  // Load topology on mount
  useEffect(() => {
    fetch('/api/topology')
      .then(r => r.json())
      .then(setTopology)
      .catch(() => {})
  }, [])

  // Digital twin impact on selection
  useEffect(() => {
    if (selected) {
      fetch(`/api/digital_twin/impact?failure_point=${selected.id}`)
        .then(r => r.json()).then(setSelectedImpact).catch(() => {})
    } else {
      setSelectedImpact(null)
    }
  }, [selected])

  // Re-draw whenever topology structure changes
  useEffect(() => {
    if (topology && svgRef.current) {
      try {
        setRenderError(null)
        drawTopology()
      } catch (err) {
        console.error("D3 Render Error:", err)
        setRenderError(err.toString())
      }
    }
  }, [topology, editMode, action, linkSrc])

  // Live Telemetry Animation
  useEffect(() => {
    if (!topology || !svgRef.current || !globalMetrics?.interface) return
    const svg = d3.select(svgRef.current)

    // Update node health colors
    svg.selectAll('.nodes g').each(function(d) {
      if (!d) return
      const health = getHealth(d.id)
      const healthColor = { healthy: ROLE_COLORS[d.role] || '#64748b', critical: '#ef4444', high: '#f97316', warning: '#f59e0b' }[health]
      const el = d3.select(this)
      
      el.select('.node-body')
        .transition().duration(500)
        .attr('fill', `${healthColor}22`)
        .attr('stroke', healthColor)
        
      el.select('.node-label')
        .transition().duration(500)
        .attr('fill', health === 'healthy' ? 'var(--text-secondary)' : healthColor)
    })

    // Update link strokes and spawn packets
    svg.selectAll('.links line').each(function(d) {
      if (!d || !d.source || !d.target) return
      const intf = globalMetrics.interface.find(i => 
        (i.device_id === d.source.id && i.interface === d.src_intf) || 
        (i.device_id === d.target.id && i.interface === d.dst_intf) ||
        (i.device_id === d.source.id && i.device_id !== d.target.id)
      )
      
      if (intf) {
        const util = Math.max(intf.util_out_pct || 0, intf.util_in_pct || 0)
        let stroke = d.mpls_enabled ? 'rgba(59,130,246,0.5)' : 'rgba(99,130,201,0.25)'
        if (util > 90) stroke = '#ef4444'
        else if (util > 75) stroke = '#f97316'
        
        d3.select(this).transition().duration(500).attr('stroke', stroke)

        // Spawn particles if bandwidth is active
        if (util > 5 && Math.random() > 0.4) {
            const particleG = svg.select('.particles')
            if (!particleG.empty()) {
              const p = particleG.append('circle')
                .attr('r', 2)
                .attr('fill', stroke === '#ef4444' ? '#ef4444' : '#06b6d4')
                .attr('cx', d.source.x)
                .attr('cy', d.source.y)
                
              p.transition()
                .duration(1000 + Math.random() * 500)
                .attr('cx', d.target.x)
                .attr('cy', d.target.y)
                .style('opacity', 0)
                .remove()
            }
        }
      }
    })
  }, [globalMetrics, alerts, topology])

  function getHealth(deviceId) {
    const a = alerts.find(al => al.device_id === deviceId)
    if (!a || a.fault_type === 'NORMAL') return 'healthy'
    if (a.severity === 'CRITICAL') return 'critical'
    if (a.severity === 'HIGH')     return 'high'
    return 'warning'
  }

  function drawTopology() {
    if (!svgRef.current || !topology) return
    const container = svgRef.current.parentElement
    const W = container.clientWidth  || 900
    const H = container.clientHeight || 520

    // Kill old simulation
    if (simRef.current) simRef.current.stop()
    d3.select(svgRef.current).selectAll('*').remove()

    const svg = d3.select(svgRef.current)
      .attr('viewBox', `0 0 ${W} ${H}`)
      .style('background', 'transparent')
      .style('cursor', action === EDIT_ACTIONS.ADD_LINK ? 'crosshair' : 'default')

    // Defs
    const defs = svg.append('defs')
    const glow = defs.append('filter').attr('id', 'glow')
    glow.append('feGaussianBlur').attr('stdDeviation', 3).attr('result', 'blur')
    const merge = glow.append('feMerge')
    merge.append('feMergeNode').attr('in', 'blur')
    merge.append('feMergeNode').attr('in', 'SourceGraphic')

    const editGlow = defs.append('filter').attr('id', 'edit-glow')
    editGlow.append('feGaussianBlur').attr('stdDeviation', 6).attr('result', 'blur')
    const editMerge = editGlow.append('feMerge')
    editMerge.append('feMergeNode').attr('in', 'blur')
    editMerge.append('feMergeNode').attr('in', 'SourceGraphic')

    defs.append('marker').attr('id', 'arrow')
      .attr('viewBox', '0 -5 10 10').attr('refX', 20).attr('refY', 0)
      .attr('markerWidth', 5).attr('markerHeight', 5).attr('orient', 'auto')
      .append('path').attr('d', 'M0,-5L10,0L0,5').attr('fill', 'rgba(99,130,201,0.5)')

    // Zoom + Pan
    const g = svg.append('g')
    gRef.current = g
    svg.call(d3.zoom().scaleExtent([0.3, 3]).on('zoom', e => g.attr('transform', e.transform)))

    // Build node list with saved or computed positions
    const savedPos = topology.positions || {}
    const nodes = topology.nodes.map(n => ({
      ...n,
      x: savedPos[n.id]?.x ?? (W / 2 + (Math.random() - 0.5) * 300),
      y: savedPos[n.id]?.y ?? (H / 2 + (Math.random() - 0.5) * 200),
      fx: savedPos[n.id] ? savedPos[n.id].x : null,
      fy: savedPos[n.id] ? savedPos[n.id].y : null,
    }))

    const nodeMap = Object.fromEntries(nodes.map(n => [n.id, n]))

    const linkData = topology.links.map(l => ({
      ...l,
      source: nodeMap[l.source] || l.source,
      target: nodeMap[l.target] || l.target,
    }))

    // Force simulation
    const sim = d3.forceSimulation(nodes)
      .force('link', d3.forceLink(linkData).id(d => d.id).distance(130).strength(0.4))
      .force('charge', d3.forceManyBody().strength(-600))
      .force('center', d3.forceCenter(W / 2, H / 2))
      .force('collision', d3.forceCollide(50))
    simRef.current = sim

    // Particles group (below nodes, above links)
    g.append('g').attr('class', 'particles')

    // Draw links
    const linkG = g.append('g').attr('class', 'links')
    const linkEls = linkG.selectAll('line').data(linkData).enter().append('line')
      .attr('id', d => `link-${d.id.replace(/[^a-zA-Z0-9-]/g, '')}`)
      .attr('stroke', d => d.mpls_enabled ? 'rgba(59,130,246,0.5)' : 'rgba(99,130,201,0.25)')
      .attr('stroke-width', d => d.bandwidth_mbps >= 1000 ? 3 : 1.5)
      .attr('stroke-dasharray', d => d.mpls_enabled ? null : '5,4')
      .attr('marker-end', 'url(#arrow)')
      .style('cursor', editMode && action === EDIT_ACTIONS.DELETE ? 'pointer' : 'default')
      .on('click', (event, d) => {
        if (editMode && action === EDIT_ACTIONS.DELETE) {
          event.stopPropagation()
          setTopology(prev => ({
            ...prev,
            links: prev.links.filter(l => l.id !== d.id),
          }))
        }
      })
      .on('mouseover', function(event, d) {
        if (editMode && action === EDIT_ACTIONS.DELETE)
          d3.select(this).attr('stroke', '#ef4444').attr('stroke-width', 3)
      })
      .on('mouseout', function(event, d) {
        d3.select(this)
          .attr('stroke', d.mpls_enabled ? 'rgba(59,130,246,0.5)' : 'rgba(99,130,201,0.25)')
          .attr('stroke-width', d.bandwidth_mbps >= 1000 ? 3 : 1.5)
      })

    // Bandwidth labels on links
    const bwG = g.append('g').attr('class', 'bw-labels')
    const bwLabels = bwG.selectAll('text').data(linkData).enter().append('text')
      .attr('text-anchor', 'middle').attr('font-size', '9px')
      .attr('fill', 'rgba(99,130,201,0.55)')
      .text(d => d.bandwidth_mbps >= 1000 ? `${d.bandwidth_mbps/1000}G` : `${d.bandwidth_mbps}M`)

    // SD-WAN tunnels
    const tunnelG = g.append('g').attr('class', 'tunnels')
    topology.tunnels?.forEach(t => {
      const src = nodeMap[t.source], dst = nodeMap[t.target]
      if (!src || !dst) return
      tunnelG.append('path')
        .attr('d', `M${src.x},${src.y} Q${(src.x+dst.x)/2},${Math.min(src.y,dst.y)-50} ${dst.x},${dst.y}`)
        .attr('stroke', 'rgba(6,182,212,0.3)').attr('stroke-width', 1)
        .attr('stroke-dasharray', '5,5').attr('fill', 'none')
    })

    // Draw nodes
    const nodeG = g.append('g').attr('class', 'nodes')
    const nodeEls = nodeG.selectAll('g').data(nodes).enter().append('g')
      .style('cursor', editMode ? (action === EDIT_ACTIONS.DELETE ? 'pointer' : 'move') : 'pointer')

    nodes.forEach((n, idx) => {
      const health     = getHealth(n.id)
      const roleColor  = ROLE_COLORS[n.role] || '#64748b'
      const healthColor = { healthy: roleColor, critical: '#ef4444', high: '#f97316', warning: '#f59e0b' }[health]
      const isLinkSrc  = linkSrc?.id === n.id
      const isSelected = selected?.id === n.id

      const gEl = d3.select(nodeEls.nodes()[idx])

      // Health ring
      if (health !== 'healthy' || isLinkSrc) {
        gEl.append('circle').attr('r', 26).attr('fill', 'none')
          .attr('stroke', isLinkSrc ? '#06b6d4' : healthColor)
          .attr('stroke-width', isLinkSrc ? 2.5 : 2)
          .attr('stroke-dasharray', health === 'critical' || isLinkSrc ? null : '4,2')
          .attr('opacity', 0.7)
          .attr('filter', isLinkSrc ? 'url(#edit-glow)' : null)
      }

      // Edit-mode ring
      if (editMode) {
        gEl.append('circle').attr('r', 22).attr('fill', 'none')
          .attr('stroke', action === EDIT_ACTIONS.DELETE ? 'rgba(239,68,68,0.3)' : 'rgba(6,182,212,0.2)')
          .attr('stroke-width', 1.5)
          .attr('stroke-dasharray', '3,2')
      }

      // Main body
      gEl.append('circle').attr('class', 'node-body').attr('r', 18)
        .attr('fill', `${healthColor}22`)
        .attr('stroke', isSelected ? '#ffffff' : healthColor)
        .attr('stroke-width', isSelected ? 2.5 : 1.5)
        .attr('filter', health !== 'healthy' ? 'url(#glow)' : null)

      gEl.append('text').attr('text-anchor', 'middle').attr('dominant-baseline', 'central')
        .attr('font-size', '13px').text(ROLE_ICONS[n.role] || '■')

      gEl.append('text').attr('class', 'node-label').attr('text-anchor', 'middle').attr('y', 28)
        .attr('font-size', '10px').attr('font-weight', '600')
        .attr('fill', health === 'healthy' ? 'var(--text-secondary)' : healthColor)
        .text(n.id)

      gEl.append('text').attr('text-anchor', 'middle').attr('y', 40)
        .attr('font-size', '9px').attr('fill', 'var(--text-muted)').text(n.role)
    })

    // Node interactions
    nodeEls
      .on('click', (event, d) => {
        event.stopPropagation()
        if (editMode && action === EDIT_ACTIONS.DELETE) {
          setTopology(prev => ({
            ...prev,
            nodes: prev.nodes.filter(n => n.id !== d.id),
            links: prev.links.filter(l => l.source !== d.id && l.target !== d.id),
          }))
          return
        }
        if (editMode && action === EDIT_ACTIONS.ADD_LINK) {
          if (!linkSrc) {
            setLinkSrc(d)
          } else if (linkSrc.id !== d.id) {
            setPendingLink({ src: linkSrc, dst: d })
            setLinkSrc(null)
            setAction(EDIT_ACTIONS.NONE)
          }
          return
        }
        if (editMode) return
        setSelected(prev => prev?.id === d.id ? null : d)
      })
      .on('dblclick', (event, d) => {
        event.stopPropagation()
        if (editMode) {
          sim.alphaTarget(0)
          // Freeze this node
          d.fx = d.x; d.fy = d.y
          setEditingNode({ ...topology.nodes.find(n => n.id === d.id) })
        }
      })
      .call(
        d3.drag()
          .on('start', (event, d) => {
            if (!event.active) sim.alphaTarget(0.3).restart()
            d.fx = d.x; d.fy = d.y
            d._dragStartX = d.x; d._dragStartY = d.y
          })
          .on('drag', (event, d) => {
            d.fx = event.x; d.fy = event.y
          })
          .on('end', (event, d) => {
            if (!event.active) sim.alphaTarget(0)
            // Keep fixed position after drag (user placed it)
            d.fx = d.x; d.fy = d.y
            
            // Only update positions in topology state if it actually moved
            if (d._dragStartX !== d.x || d._dragStartY !== d.y) {
              setTopology(prev => ({
                ...prev,
                positions: { ...(prev.positions || {}), [d.id]: { x: d.x, y: d.y } },
              }))
            }
          })
      )

    // Simulation tick
    sim.on('tick', () => {
      linkEls
        .attr('x1', d => d.source.x).attr('y1', d => d.source.y)
        .attr('x2', d => d.target.x).attr('y2', d => d.target.y)

      bwLabels
        .attr('x', d => (d.source.x + d.target.x) / 2)
        .attr('y', d => (d.source.y + d.target.y) / 2 - 5)

      nodeEls.attr('transform', d => `translate(${d.x},${d.y})`)
    })

    // Legend
    const legend = svg.append('g').attr('transform', `translate(${W - 165}, 16)`)
    legend.append('rect').attr('width', 148).attr('height', 120).attr('rx', 8)
      .attr('fill', 'rgba(17,24,39,0.9)').attr('stroke', 'rgba(99,130,201,0.2)')
    legend.append('text').attr('x', 10).attr('y', 18).attr('font-size', 10)
      .attr('fill', '#94a3b8').attr('font-weight', '600').text('LEGEND')
    ;[
      { color: '#3b82f6', label: 'MPLS Underlay', dash: null, line: true },
      { color: '#06b6d4', label: 'SD-WAN Tunnel', dash: '5,3', line: true },
      { color: '#22c55e', label: 'Healthy' },
      { color: '#f97316', label: 'Warning' },
      { color: '#ef4444', label: 'Critical' },
    ].forEach((item, i) => {
      const y = 32 + i * 17
      if (item.line) {
        legend.append('line').attr('x1', 10).attr('y1', y).attr('x2', 30).attr('y2', y)
          .attr('stroke', item.color).attr('stroke-width', item.dash ? 1 : 2)
          .attr('stroke-dasharray', item.dash || null)
      } else {
        legend.append('circle').attr('cx', 18).attr('cy', y).attr('r', 5)
          .attr('fill', `${item.color}33`).attr('stroke', item.color).attr('stroke-width', 1.5)
      }
      legend.append('text').attr('x', 36).attr('y', y + 4)
        .attr('font-size', 9).attr('fill', '#94a3b8').text(item.label)
    })
  }

  // ── Handlers ──────────────────────────────────────────────────────────────

  const handleAddNode = (newNode) => {
    setTopology(prev => ({
      ...prev,
      nodes: [...prev.nodes, newNode],
    }))
    setAddingNode(false)
  }

  const handleSaveNodeEdit = (updatedNode) => {
    setTopology(prev => ({
      ...prev,
      nodes: prev.nodes.map(n => n.id === updatedNode.id ? { ...n, ...updatedNode } : n),
    }))
    setEditingNode(null)
  }

  const handleDeleteNode = (nodeId) => {
    setTopology(prev => ({
      ...prev,
      nodes: prev.nodes.filter(n => n.id !== nodeId),
      links: prev.links.filter(l => l.source !== nodeId && l.target !== nodeId),
    }))
    setEditingNode(null)
  }

  const handleConfirmLink = (linkProps) => {
    if (!pendingLink) return
    const newLink = {
      id: `${pendingLink.src.id}--${pendingLink.dst.id}-${uid()}`,
      source: pendingLink.src.id,
      target: pendingLink.dst.id,
      ...linkProps,
    }
    setTopology(prev => ({ ...prev, links: [...prev.links, newLink] }))
    setPendingLink(null)
  }

  const handleSave = async () => {
    try {
      const r = await fetch('/api/topology/custom', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          nodes: topology.nodes,
          links: topology.links.map(l => ({
            ...l,
            source: typeof l.source === 'object' ? l.source.id : l.source,
            target: typeof l.target === 'object' ? l.target.id : l.target,
          })),
          tunnels: topology.tunnels || [],
          positions: topology.positions || {},
        }),
      })
      const data = await r.json()
      setSaveMsg(`✅ Saved (${data.node_count} nodes, ${data.link_count} links)`)
      setTimeout(() => setSaveMsg(''), 3000)
    } catch {
      setSaveMsg('❌ Save failed')
      setTimeout(() => setSaveMsg(''), 3000)
    }
  }

  const handleReset = async () => {
    if (!window.confirm('Reset to default topology? Your custom layout will be deleted.')) return
    await fetch('/api/topology/custom', { method: 'DELETE' })
    const topo = await fetch('/api/topology').then(r => r.json())
    setTopology(topo)
    setSaveMsg('↩ Reset to default')
    setTimeout(() => setSaveMsg(''), 3000)
  }

  const toggleEdit = () => {
    setEditMode(e => !e)
    setAction(EDIT_ACTIONS.NONE)
    setEditingNode(null)
    setAddingNode(false)
    setLinkSrc(null)
    setPendingLink(null)
    setSelected(null)
  }

  const setEditAction = (a) => {
    setAction(prev => prev === a ? EDIT_ACTIONS.NONE : a)
    setAddingNode(a === EDIT_ACTIONS.ADD_NODE)
    if (a !== EDIT_ACTIONS.ADD_LINK) { setLinkSrc(null) }
    setEditingNode(null)
  }

  const selectedAlert = selected ? alerts.find(a => a.device_id === selected.id) : null

  // ── Render ────────────────────────────────────────────────────────────────

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16, height: 'calc(100vh - 100px)' }}>
      {/* Main topology card */}
      <div className="card" style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
        {/* Header */}
        <div className="card-header" style={{ flexShrink: 0 }}>
          <span className="card-title">🌐 SD-WAN/MPLS Network Topology</span>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            {saveMsg && (
              <span style={{ fontSize: 11, color: saveMsg.startsWith('✅') ? 'var(--accent-green)' : saveMsg.startsWith('↩') ? 'var(--accent-yellow)' : 'var(--severity-critical)' }}>
                {saveMsg}
              </span>
            )}
            {!editMode && (
              <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>Drag nodes · Click for details · Scroll to zoom</span>
            )}
            <button
              className={`btn ${editMode ? 'btn-primary' : 'btn-ghost'}`}
              style={{ fontSize: 11, height: 28 }}
              onClick={toggleEdit}
            >
              {editMode ? '✅ Done Editing' : '✏️ Edit Topology'}
            </button>
          </div>
        </div>

        {/* Edit toolbar */}
        {editMode && (
          <div style={{
            flexShrink: 0, padding: '8px 12px', borderBottom: '1px solid var(--border)',
            display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap',
            background: 'rgba(59,130,246,0.04)',
          }}>
            <span style={{ fontSize: 10, color: 'var(--text-muted)', fontWeight: 600, marginRight: 4 }}>EDIT MODE</span>

            <button
              className={`btn ${action === EDIT_ACTIONS.ADD_NODE || addingNode ? 'btn-primary' : 'btn-ghost'}`}
              style={{ fontSize: 11, height: 28 }}
              onClick={() => setEditAction(EDIT_ACTIONS.ADD_NODE)}
            >➕ Add Node</button>

            <button
              className={`btn ${action === EDIT_ACTIONS.ADD_LINK ? 'btn-primary' : 'btn-ghost'}`}
              style={{ fontSize: 11, height: 28 }}
              onClick={() => setEditAction(EDIT_ACTIONS.ADD_LINK)}
            >🔗 Add Link</button>

            <button
              className={`btn ${action === EDIT_ACTIONS.DELETE ? 'btn-ghost' : 'btn-ghost'}`}
              style={{ fontSize: 11, height: 28, color: action === EDIT_ACTIONS.DELETE ? 'var(--severity-critical)' : undefined, border: action === EDIT_ACTIONS.DELETE ? '1px solid var(--severity-critical)' : undefined }}
              onClick={() => setEditAction(EDIT_ACTIONS.DELETE)}
            >🗑 Delete Mode</button>

            <div style={{ flex: 1 }} />

            <button className="btn btn-ghost" style={{ fontSize: 11, height: 28 }} onClick={handleSave}>
              💾 Save
            </button>
            <button className="btn btn-ghost" style={{ fontSize: 11, height: 28, color: 'var(--accent-yellow)' }} onClick={handleReset}>
              ↩ Reset
            </button>
          </div>
        )}

        {/* Canvas */}
        <div style={{ flex: 1, position: 'relative', overflow: 'hidden' }}>
          {renderError && (
            <div style={{ position:'absolute', inset:0, zIndex:50, background:'rgba(0,0,0,0.8)', color:'red', padding:20 }}>
              <h3>Topology Render Error</h3>
              <pre>{renderError}</pre>
            </div>
          )}
          <svg ref={svgRef} style={{ width: '100%', height: '100%' }} />

          {/* Overlays */}
          {editMode && action === EDIT_ACTIONS.ADD_LINK && !pendingLink && (
            <AddLinkBanner srcNode={linkSrc} onCancel={() => { setAction(EDIT_ACTIONS.NONE); setLinkSrc(null) }} />
          )}
          {pendingLink && (
            <LinkForm
              src={pendingLink.src} dst={pendingLink.dst}
              onConfirm={handleConfirmLink}
              onCancel={() => { setPendingLink(null); setAction(EDIT_ACTIONS.NONE) }}
            />
          )}
          {addingNode && (
            <AddNodeForm onAdd={handleAddNode} onClose={() => { setAddingNode(false); setAction(EDIT_ACTIONS.NONE) }} />
          )}
          {editingNode && (
            <NodeEditor
              node={editingNode}
              onSave={handleSaveNodeEdit}
              onDelete={handleDeleteNode}
              onClose={() => setEditingNode(null)}
            />
          )}

          {/* Edit hint */}
          {editMode && action === EDIT_ACTIONS.NONE && !editingNode && !addingNode && (
            <div style={{
              position: 'absolute', bottom: 12, left: '50%', transform: 'translateX(-50%)',
              fontSize: 10, color: 'var(--text-muted)', background: 'rgba(17,24,39,0.85)',
              padding: '4px 12px', borderRadius: 20, pointerEvents: 'none',
            }}>
              Double-click any node to edit its properties
            </div>
          )}
        </div>
      </div>

      {/* Selected device details */}
      {selected && !editMode && (
        <div className="card" style={{ flexShrink: 0 }}>
          <div className="card-header">
            <span className="card-title">📋 {selected.id} — Device Details</span>
            <button className="btn btn-ghost btn-sm" onClick={() => setSelected(null)}>✕</button>
          </div>
          <div className="card-body">
            <div className="grid grid-3" style={{ gap: 12 }}>
              <div>
                <div className="text-xs text-muted mb-2">DEVICE INFO</div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12 }}>
                  <div><span className="text-muted">Role:</span> <strong>{selected.role}</strong></div>
                  <div><span className="text-muted">Site:</span> <strong>{selected.site}</strong></div>
                  <div><span className="text-muted">Loopback:</span> <span className="font-mono" style={{ color: 'var(--accent-cyan)' }}>{selected.loopback_ip}</span></div>
                  <div><span className="text-muted">BGP AS:</span> <span className="font-mono">{selected.bgp_asn}</span></div>
                  <div><span className="text-muted">SD-WAN:</span> <span>{selected.sdwan_enabled ? '✅ Yes' : '—'}</span></div>
                </div>
              </div>
              <div>
                <div className="text-xs text-muted mb-2">PROTOCOLS</div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12 }}>
                  <div>MPLS LDP / OSPF Area 0</div>
                  <div>BGP iBGP (AS {selected.bgp_asn || 65000})</div>
                  <div>QoS: EF/AF41/AF21/BE</div>
                  {selected.sdwan_enabled && <div>IPSec SD-WAN Overlay</div>}
                </div>
              </div>
              {selectedAlert && selectedAlert.fault_type !== 'NORMAL' ? (
                <div>
                  <div className="text-xs text-muted mb-2">ACTIVE ALERT</div>
                  <div className={`badge badge-${selectedAlert.severity?.toLowerCase()}`} style={{ marginBottom: 6 }}>
                    {selectedAlert.severity}
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--text-secondary)' }}>
                    {selectedAlert.fault_type?.replace(/_/g, ' ')}
                  </div>
                  <div style={{ fontSize: 11, marginTop: 4 }}>
                    Confidence: <strong>{Math.round((selectedAlert.confidence || 0) * 100)}%</strong>
                  </div>
                  {selectedAlert.tti_minutes && (
                    <div style={{ fontSize: 11, color: 'var(--accent-yellow)', marginTop: 2 }}>
                      TTI: {selectedAlert.tti_minutes} min
                    </div>
                  )}
                </div>
              ) : (
                <div>
                  <div className="text-xs text-muted mb-2">HEALTH STATUS</div>
                  <div className="device-status">
                    <div className="status-dot up" />
                    <span style={{ fontSize: 12 }}>Nominal</span>
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 6 }}>No predictive alerts</div>
                </div>
              )}
              {selectedImpact && (
                <div>
                  <div className="text-xs text-muted mb-2">DIGITAL TWIN IMPACT</div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12 }}>
                    <div><span className="text-muted">Status:</span> <strong>{selectedImpact.status === 'ok' ? 'Nominal' : 'Impact Detected'}</strong></div>
                    {selectedImpact.affected_services?.length > 0 && (
                      <div><span className="text-muted">Services at Risk:</span> <span style={{ color: 'var(--severity-critical)' }}>{selectedImpact.affected_services.join(', ')}</span></div>
                    )}
                    {selectedImpact.estimated_users_affected > 0 && (
                      <div><span className="text-muted">Users Affected:</span> <strong>{selectedImpact.estimated_users_affected}</strong></div>
                    )}
                    {selectedImpact.time_to_impact && (
                      <div><span className="text-muted">Time to Impact:</span> <span style={{ color: 'var(--accent-yellow)' }}>{selectedImpact.time_to_impact}</span></div>
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
