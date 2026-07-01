"""
telemetry_simulator.py — Realistic Network Telemetry Generator

Produces time-series telemetry for all devices in the topology:
  - Interface utilisation (bps in/out, errors, drops)
  - Latency and jitter (RTT probes between sites)
  - BGP/OSPF adjacency state + route count
  - IPSec tunnel metrics (SA state, packet loss, rekey events)
  - QoS queue statistics
  - SD-WAN controller health

Each metric follows realistic base patterns with configurable noise and
fault injection hooks (called by fault_injector.py).
"""

import time
import math
import random
import threading
import queue
import sqlite3
import json
from datetime import datetime, timezone
from typing import Dict, List, Optional, Callable
from simulation.config_manager import get_config_manager
from simulation.event_bus import get_event_bus
from simulation.topology import get_topology, MPLSTopology

# ── Dynamic Profiles ────────────────────────────────────────────────────────────

def get_traffic_profile(device):
    role = device.role.upper()
    if 'CE' in role: return {"peak_mbps": 50, "base_mbps": 10, "peak_hours": (8, 18)}
    elif 'HUB' in role: return {"peak_mbps": 200, "base_mbps": 40, "peak_hours": (7, 22)}
    elif 'DC' in role or 'P' in role: return {"peak_mbps": 500, "base_mbps": 80, "peak_hours": (0, 24)}
    return {"peak_mbps": 50, "base_mbps": 10, "peak_hours": (8, 18)}

def get_latency_profile(src_dev, dst_dev):
    dist = (hash(src_dev.device_id) ^ hash(dst_dev.device_id)) % 15 + 2
    return {"base_ms": float(dist), "jitter_ms": dist * 0.1}

# ── Fault Injection State ─────────────────────────────────────────────────────

class FaultState:
    """Global fault injection state — modified by fault_injector.py."""
    def __init__(self):
        self._lock = threading.Lock()
        self._faults: Dict[str, dict] = {}  # fault_id -> fault config

    def inject(self, fault_id: str, config: dict):
        with self._lock:
            self._faults[fault_id] = config

    def clear(self, fault_id: str):
        with self._lock:
            self._faults.pop(fault_id, None)

    def get_all(self) -> Dict[str, dict]:
        with self._lock:
            return dict(self._faults)

    def is_device_affected(self, device_id: str) -> Optional[dict]:
        with self._lock:
            for f in self._faults.values():
                if device_id in f.get("affected_devices", []):
                    return f
        return None

    def is_link_affected(self, link_id: str) -> Optional[dict]:
        with self._lock:
            for f in self._faults.values():
                if link_id in f.get("affected_links", []):
                    return f
        return None

FAULT_STATE = FaultState()

# ── Telemetry Generator ───────────────────────────────────────────────────────

class TelemetrySimulator:
    """
    Generates realistic streaming telemetry for the simulated topology.
    
    Publishes metrics to:
      1. An in-memory queue (for real-time consumers)
      2. SQLite database (for historical queries and ML training)
    """

    def __init__(self, db_path: str = "data/telemetry_db/metrics.db",
                 interval_sec: float = 10.0):
        self.topo: MPLSTopology = get_topology()
        self.db_path = db_path
        self.interval_sec = interval_sec
        self.metric_queue: queue.Queue = queue.Queue(maxsize=10000)
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._tick = 0
        self._bgp_states: Dict[str, str] = {}      # device_id -> "ESTABLISHED"|"IDLE"|"ACTIVE"
        self._ospf_adj: Dict[str, bool] = {}        # link_id -> True/False
        self._tunnel_sas: Dict[str, dict] = {}      # tunnel_id -> SA state dict
        self._init_protocol_states()
        self._init_db()

    def reload_topology(self):
        """Called by API when custom topology is saved to dynamically reload state."""
        self.topo = get_topology()
        self.topo.reload()
        self._init_protocol_states()
        # Newly added links/devices will now be included in the next tick

    # ── Initialisation ────────────────────────────────────────────────────────

    def _init_protocol_states(self):
        for dev_id in self.topo.get_device_ids():
            self._bgp_states[dev_id] = "ESTABLISHED"
        for link_id in self.topo.links:
            self._ospf_adj[link_id] = True
        for tid, tunnel in self.topo.tunnels.items():
            self._tunnel_sas[tid] = {
                "state": "UP",
                "sa_established_at": time.time(),
                "packets_sent": 0,
                "packets_lost": 0,
                "rekey_count": 0,
            }

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.executescript("""
            CREATE TABLE IF NOT EXISTS interface_metrics (
                ts INTEGER, device_id TEXT, interface TEXT,
                util_in_bps REAL, util_out_bps REAL,
                util_in_pct REAL, util_out_pct REAL,
                errors_in INTEGER, errors_out INTEGER,
                drops INTEGER, bandwidth_mbps INTEGER,
                fault_label TEXT DEFAULT NULL
            );
            CREATE TABLE IF NOT EXISTS latency_metrics (
                ts INTEGER, src_device TEXT, dst_device TEXT,
                rtt_ms REAL, jitter_ms REAL, packet_loss_pct REAL,
                fault_label TEXT DEFAULT NULL
            );
            CREATE TABLE IF NOT EXISTS bgp_events (
                ts INTEGER, device_id TEXT, peer TEXT,
                old_state TEXT, new_state TEXT, reason TEXT,
                fault_label TEXT DEFAULT NULL
            );
            CREATE TABLE IF NOT EXISTS ospf_events (
                ts INTEGER, link_id TEXT, src_device TEXT, dst_device TEXT,
                event TEXT, reason TEXT,
                fault_label TEXT DEFAULT NULL
            );
            CREATE TABLE IF NOT EXISTS tunnel_metrics (
                ts INTEGER, tunnel_id TEXT, src_device TEXT, dst_device TEXT,
                state TEXT, packet_loss_pct REAL, jitter_ms REAL,
                rekey_pending INTEGER, sa_age_sec INTEGER,
                fault_label TEXT DEFAULT NULL
            );
            CREATE TABLE IF NOT EXISTS qos_metrics (
                ts INTEGER, device_id TEXT, interface TEXT,
                ef_queue_depth INTEGER, af41_drops INTEGER,
                be_drops INTEGER, total_drops INTEGER,
                fault_label TEXT DEFAULT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_if_ts ON interface_metrics(ts);
            CREATE INDEX IF NOT EXISTS idx_lat_ts ON latency_metrics(ts);
        """)
        conn.commit()
        conn.close()

    # ── Main Loop ─────────────────────────────────────────────────────────────

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)

    def _run(self):
        eb = get_event_bus()
        while self._running:
            ts = int(time.time())
            metrics = []
            fault_label = self._current_fault_label()

            metrics += self._gen_interface_metrics(ts, fault_label)
            metrics += self._gen_latency_metrics(ts, fault_label)
            metrics += self._gen_tunnel_metrics(ts, fault_label)
            metrics += self._gen_qos_metrics(ts, fault_label)

            # BGP/OSPF events (generated probabilistically or via faults)
            self._update_bgp_states(ts, fault_label)
            self._update_ospf_states(ts, fault_label)

            self._tick += 1
            self._store_metrics(metrics)
            
            # Publish telemetry tick to the event bus
            eb.publish("telemetry.tick", metrics)

            for m in metrics:
                try:
                    self.metric_queue.put_nowait(m)
                except queue.Full:
                    pass

            time.sleep(self.interval_sec)

    # ── Interface Metrics ─────────────────────────────────────────────────────

    def _gen_interface_metrics(self, ts: int, fault_label: str) -> List[dict]:
        records = []
        hour = datetime.fromtimestamp(ts).hour
        for dev_id, device in self.topo.devices.items():
            profile = get_traffic_profile(device)
            for intf_name, intf in device.interfaces.items():
                bw_bps = intf.bandwidth_mbps * 1_000_000
                base_util = self._calc_utilization(hour, profile, intf.bandwidth_mbps)

                # Apply fault multiplier
                fault = FAULT_STATE.is_device_affected(dev_id)
                if fault:
                    fault_type = fault.get("type", "")
                    if fault_type == "congestion":
                        # Progressive congestion buildup
                        buildup = fault.get("buildup_factor", 1.0)
                        base_util = min(base_util * buildup, 0.98)
                    elif fault_type == "link_down":
                        base_util = 0.0
                    elif fault_type == "chaos":
                        base_util = random.uniform(0.1, 0.99)

                util_out = base_util + self._noise(0.03)
                util_in  = base_util * 0.7 + self._noise(0.02)
                util_out = max(0.0, min(1.0, util_out))
                util_in  = max(0.0, min(1.0, util_in))

                # Error counters — slightly elevated during faults
                error_rate = 0.0001 if not fault else 0.005
                drops_rate = 0.0 if util_out < 0.85 else (util_out - 0.85) * 0.1

                rec = {
                    "type": "interface",
                    "ts": ts,
                    "device_id": dev_id,
                    "interface": intf_name,
                    "util_in_bps": util_in * bw_bps,
                    "util_out_bps": util_out * bw_bps,
                    "util_in_pct": util_in * 100,
                    "util_out_pct": util_out * 100,
                    "errors_in": int(random.expovariate(1 / max(error_rate * bw_bps, 0.001))),
                    "errors_out": int(random.expovariate(1 / max(error_rate * bw_bps, 0.001))),
                    "drops": int(drops_rate * bw_bps / 1500),
                    "bandwidth_mbps": intf.bandwidth_mbps,
                    "fault_label": fault_label,
                }
                records.append(rec)
        return records

    # ── Latency Metrics ───────────────────────────────────────────────────────

    def _gen_latency_metrics(self, ts: int, fault_label: str) -> List[dict]:
        records = []
        for link_id, link in self.topo.links.items():
            src = link.src_device
            dst = link.dst_device
            src_dev = self.topo.devices.get(link.src_device)
            dst_dev = self.topo.devices.get(link.dst_device)
            if not src_dev or not dst_dev: continue

            profile = get_latency_profile(src_dev, dst_dev)
            base_rtt = profile["base_ms"]
            base_jitter = profile["jitter_ms"]

            # Check if relevant link is faulted
            fault_src = FAULT_STATE.is_device_affected(link.src_device)
            fault_dst = FAULT_STATE.is_device_affected(link.dst_device)
            if fault_src or fault_dst:
                f = fault_src or fault_dst
                if f.get("type") == "latency_drift":
                    drift = f.get("drift_ms", 0)
                    base_rtt += drift
                    base_jitter *= 3
                elif f.get("type") == "link_down":
                    base_rtt = 9999
                    base_jitter = 9999
                elif f.get("type") == "chaos":
                    base_rtt += random.uniform(50, 300)
                    base_jitter *= random.uniform(5, 20)

            rtt = max(0.1, base_rtt + self._noise(base_jitter))
            jitter = max(0.0, base_jitter + abs(self._noise(0.1)))

            # Packet loss (normally ~0, elevated during faults)
            loss_pct = 0.0
            if fault_src and fault_src.get("type") in ("congestion", "link_degraded"):
                loss_pct = random.uniform(0.5, 5.0)

            records.append({
                "type": "latency",
                "ts": ts,
                "src_device": src,
                "dst_device": dst,
                "rtt_ms": round(rtt, 3),
                "jitter_ms": round(jitter, 3),
                "packet_loss_pct": round(loss_pct, 3),
                "fault_label": fault_label,
            })
        return records

    # ── Tunnel Metrics ────────────────────────────────────────────────────────

    def _gen_tunnel_metrics(self, ts: int, fault_label: str) -> List[dict]:
        records = []
        for tid, sa in self._tunnel_sas.items():
            tunnel = self.topo.tunnels[tid]
            age = int(ts - sa["sa_established_at"])

            # Normal rekey near interval
            rekey_pending = 1 if age > (tunnel.rekey_interval_sec * 0.9) else 0
            if age >= tunnel.rekey_interval_sec:
                sa["sa_established_at"] = ts
                sa["rekey_count"] += 1
                rekey_pending = 0

            # Fault: tunnel degradation
            fault = FAULT_STATE.is_device_affected(tunnel.src_device)
            state = "UP"
            loss = random.uniform(0, 0.1)
            jitter = random.uniform(0.2, 1.0)
            if fault:
                if fault.get("type") == "tunnel_degraded":
                    loss = fault.get("loss_pct", 2.0) + self._noise(0.5)
                    jitter = random.uniform(5, 50)
                    state = "DEGRADED"
                elif fault.get("type") == "link_down":
                    state = "DOWN"
                    loss = 100.0
                elif fault.get("type") == "chaos":
                    state = random.choice(["UP", "DEGRADED", "DOWN"])
                    loss = random.uniform(10, 80)
                    jitter = random.uniform(20, 200)

            records.append({
                "type": "tunnel",
                "ts": ts,
                "tunnel_id": tid,
                "src_device": tunnel.src_device,
                "dst_device": tunnel.dst_device,
                "state": state,
                "packet_loss_pct": round(loss, 3),
                "jitter_ms": round(jitter, 3),
                "rekey_pending": rekey_pending,
                "sa_age_sec": age,
                "fault_label": fault_label,
            })
        return records

    # ── QoS Metrics ───────────────────────────────────────────────────────────

    def _gen_qos_metrics(self, ts: int, fault_label: str) -> List[dict]:
        records = []
        for dev_id in ["hub-pe01", "dc-pe01"]:
            fault = FAULT_STATE.is_device_affected(dev_id)
            congestion = fault and fault.get("type") == "congestion"
            for intf_name in list(self.topo.devices[dev_id].interfaces.keys())[:2]:
                records.append({
                    "type": "qos",
                    "ts": ts,
                    "device_id": dev_id,
                    "interface": intf_name,
                    "ef_queue_depth": random.randint(0, 5 if not congestion else 50),
                    "af41_drops": random.randint(0, 2 if not congestion else 200),
                    "be_drops": random.randint(0, 10 if not congestion else 5000),
                    "total_drops": 0,
                    "fault_label": fault_label,
                })
        return records

    # ── BGP / OSPF State Updates ──────────────────────────────────────────────

    def _update_bgp_states(self, ts: int, fault_label: str):
        for dev_id in self.topo.get_device_ids():
            fault = FAULT_STATE.is_device_affected(dev_id)
            current = self._bgp_states[dev_id]
            new_state = current

            if fault and fault.get("type") == "bgp_flap":
                # Simulate flapping
                flap_prob = fault.get("flap_prob", 0.3)
                if random.random() < flap_prob:
                    new_state = random.choice(["IDLE", "ACTIVE", "ESTABLISHED"])
            elif not fault and current != "ESTABLISHED":
                # Natural recovery
                if random.random() < 0.4:
                    new_state = "ESTABLISHED"

            if new_state != current:
                self._bgp_states[dev_id] = new_state
                event = {
                    "type": "bgp_event",
                    "ts": ts,
                    "device_id": dev_id,
                    "peer": "hub-pe01" if "br" in dev_id else dev_id,
                    "old_state": current,
                    "new_state": new_state,
                    "reason": fault.get("reason", "unknown") if fault else "natural",
                    "fault_label": fault_label,
                }
                try:
                    self.metric_queue.put_nowait(event)
                except queue.Full:
                    pass
                self._store_bgp_event(event)

    def _update_ospf_states(self, ts: int, fault_label: str):
        for link_id, adj in self._ospf_adj.items():
            link = self.topo.links.get(link_id)
            if not link:
                continue
            fault = FAULT_STATE.is_link_affected(link_id)
            if fault and fault.get("type") in ("link_down", "mpls_failure"):
                if adj:
                    self._ospf_adj[link_id] = False
                    event = {
                        "type": "ospf_event",
                        "ts": ts,
                        "link_id": link_id,
                        "src_device": link.src_device,
                        "dst_device": link.dst_device,
                        "event": "ADJACENCY_DOWN",
                        "reason": fault.get("reason", "link failure"),
                        "fault_label": fault_label,
                    }
                    try:
                        self.metric_queue.put_nowait(event)
                    except queue.Full:
                        pass
            elif not fault and not adj:
                if random.random() < 0.2:
                    self._ospf_adj[link_id] = True

    # ── Storage ───────────────────────────────────────────────────────────────

    def _store_metrics(self, metrics: List[dict]):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        interfaces = [(m["ts"], m["device_id"], m["interface"], m["util_in_bps"], m["util_out_bps"], m["util_in_pct"], m["util_out_pct"], m["errors_in"], m["errors_out"], m["drops"], m["bandwidth_mbps"], m["fault_label"]) for m in metrics if m["type"] == "interface"]
        if interfaces:
            c.executemany("""INSERT INTO interface_metrics VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", interfaces)
            
        latencies = [(m["ts"], m["src_device"], m["dst_device"], m["rtt_ms"], m["jitter_ms"], m["packet_loss_pct"], m["fault_label"]) for m in metrics if m["type"] == "latency"]
        if latencies:
            c.executemany("""INSERT INTO latency_metrics VALUES (?,?,?,?,?,?,?)""", latencies)
            
        tunnels = [(m["ts"], m["tunnel_id"], m["src_device"], m["dst_device"], m["state"], m["packet_loss_pct"], m["jitter_ms"], m["rekey_pending"], m["sa_age_sec"], m["fault_label"]) for m in metrics if m["type"] == "tunnel"]
        if tunnels:
            c.executemany("""INSERT INTO tunnel_metrics VALUES (?,?,?,?,?,?,?,?,?,?)""", tunnels)
            
        qos = [(m["ts"], m["device_id"], m["interface"], m["ef_queue_depth"], m["af41_drops"], m["be_drops"], m["total_drops"], m["fault_label"]) for m in metrics if m["type"] == "qos"]
        if qos:
            c.executemany("""INSERT INTO qos_metrics VALUES (?,?,?,?,?,?,?,?)""", qos)
            
        conn.commit()
        conn.close()

    def _store_bgp_event(self, event: dict):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("""INSERT INTO bgp_events VALUES (?,?,?,?,?,?,?)""",
            (event["ts"], event["device_id"], event["peer"],
             event["old_state"], event["new_state"],
             event["reason"], event["fault_label"]))
        conn.commit()
        conn.close()

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _calc_utilization(self, hour: int, profile: dict, bw: int) -> float:
        """Sinusoidal daily utilization pattern."""
        ph_start, ph_end = profile["peak_hours"]
        peak = profile["peak_mbps"]
        base = profile["base_mbps"]

        if ph_start <= hour < ph_end:
            t = (hour - ph_start) / (ph_end - ph_start)
            mbps = base + (peak - base) * math.sin(math.pi * t)
        else:
            mbps = base
        return mbps / (bw if bw > 0 else 100)

    def _noise(self, sigma: float) -> float:
        return random.gauss(0, sigma)

    def _current_fault_label(self) -> Optional[str]:
        faults = FAULT_STATE.get_all()
        if not faults:
            return None
        return ",".join(f.get("label", "FAULT") for f in faults.values())

    # ── Query API (used by ML models and backend) ─────────────────────────────

    def get_recent_metrics(self, table: str, seconds: int = 3600) -> List[dict]:
        since = int(time.time()) - seconds
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute(f"SELECT * FROM {table} WHERE ts > ? ORDER BY ts DESC LIMIT 10000", (since,))
        
        # Limit memory overhead by using fetchmany instead of fetchall
        rows = []
        while True:
            chunk = c.fetchmany(1000)
            if not chunk:
                break
            rows.extend(dict(r) for r in chunk)
            
        conn.close()
        return rows

    def get_device_utilization_series(self, device_id: str, interface: str,
                                       seconds: int = 7200) -> List[dict]:
        since = int(time.time()) - seconds
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute("""SELECT ts, util_out_pct, util_in_pct, drops
                     FROM interface_metrics
                     WHERE device_id=? AND interface=? AND ts>?
                     ORDER BY ts ASC""",
                  (device_id, interface, since))
        rows = [dict(r) for r in c]
        conn.close()
        return rows
