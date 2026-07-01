"""
sdwan_controller_sim.py — SD-WAN Controller Streaming Telemetry Simulator

Stream 4 of the PS13 air-gapped telemetry pipeline:
  Streaming telemetry from SD-WAN controllers

Simulates the SD-WAN controller's real-time view:
  - Per-edge path quality scores
  - SLA compliance per application class
  - Automatic path failover events
  - Policy enforcement decisions
  - Route advertisement changes from controller

Ground-truth labelled: every row carries fault_label from FAULT_STATE.
"""

import time
import math
import random
import sqlite3
import threading
from datetime import datetime
from typing import Optional, List, Dict
from simulation.telemetry_simulator import FAULT_STATE

# ── SD-WAN Edge Registry ───────────────────────────────────────────────────────

SDWAN_EDGES = {
    "br1-ce01": {
        "controller": "sdwan-ctrl-01",
        "paths": {
            "biz-internet": {"base_latency_ms": 5.2,  "base_loss_pct": 0.01, "base_jitter_ms": 0.4,  "bw_mbps": 100},
            "lte-backup":   {"base_latency_ms": 28.0, "base_loss_pct": 0.1,  "base_jitter_ms": 5.0,  "bw_mbps": 20},
        },
        "active_path": "biz-internet",
        "site": "BRANCH-1",
    },
    "br2-ce01": {
        "controller": "sdwan-ctrl-01",
        "paths": {
            "biz-internet": {"base_latency_ms": 8.7,  "base_loss_pct": 0.01, "base_jitter_ms": 0.8,  "bw_mbps": 200},
            "lte-backup":   {"base_latency_ms": 35.0, "base_loss_pct": 0.2,  "base_jitter_ms": 8.0,  "bw_mbps": 20},
        },
        "active_path": "biz-internet",
        "site": "BRANCH-2",
    },
    "br3-ce01": {
        "controller": "sdwan-ctrl-01",
        "paths": {
            "biz-internet": {"base_latency_ms": 12.1, "base_loss_pct": 0.01, "base_jitter_ms": 1.2,  "bw_mbps": 50},
            "lte-backup":   {"base_latency_ms": 42.0, "base_loss_pct": 0.3,  "base_jitter_ms": 10.0, "bw_mbps": 10},
        },
        "active_path": "biz-internet",
        "site": "BRANCH-3",
    },
}

# SLA thresholds per application class
SLA_THRESHOLDS = {
    "VOICE":   {"latency_ms": 50,  "jitter_ms": 10,  "loss_pct": 1.0},
    "VIDEO":   {"latency_ms": 80,  "jitter_ms": 20,  "loss_pct": 1.0},
    "DATA":    {"latency_ms": 200, "jitter_ms": 50,  "loss_pct": 2.0},
    "BULK":    {"latency_ms": 500, "jitter_ms": 100, "loss_pct": 5.0},
}

# Path selection criteria weights
PATH_SELECT_CRITERIA = {
    "latency":      0.40,
    "jitter":       0.30,
    "packet_loss":  0.30,
}


def _sla_score(latency: float, jitter: float, loss: float, sla: dict) -> float:
    """Compute normalized SLA compliance score 0.0 (violated) – 1.0 (perfect)."""
    lat_score  = max(0, 1 - latency / (sla["latency_ms"] * 2))
    jit_score  = max(0, 1 - jitter  / (sla["jitter_ms"]  * 2))
    loss_score = max(0, 1 - loss    / (sla["loss_pct"]   * 2))
    return (lat_score * 0.4 + jit_score * 0.3 + loss_score * 0.3)


class SDWANControllerSim:
    """
    Simulates the SD-WAN controller's streaming telemetry feed.

    Publishes per-edge, per-path quality metrics and path selection
    events every 30 seconds. Detects SLA violations and records
    automatic failover events with ground-truth labels.
    """

    def __init__(self, db_path: str = "data/telemetry_db/metrics.db",
                 interval_sec: float = 30.0):
        self.db_path = db_path
        self.interval_sec = interval_sec
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._edge_states: Dict[str, dict] = {
            dev: {"active_path": info["active_path"], "failover_count": 0}
            for dev, info in SDWAN_EDGES.items()
        }
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.executescript("""
            CREATE TABLE IF NOT EXISTS sdwan_telemetry (
                ts                  INTEGER,
                controller_id       TEXT,
                edge_device         TEXT,
                site                TEXT,
                path_name           TEXT,
                active_path         TEXT,
                path_switched       INTEGER DEFAULT 0,
                path_switch_reason  TEXT,
                latency_ms          REAL,
                jitter_ms           REAL,
                loss_pct            REAL,
                bw_utilization_pct  REAL,
                sla_voice_met       INTEGER,
                sla_video_met       INTEGER,
                sla_data_met        INTEGER,
                sla_score           REAL,
                app_policy_active   TEXT,
                policy_violated     INTEGER DEFAULT 0,
                failover_count      INTEGER DEFAULT 0,
                fault_label         TEXT
            );

            CREATE TABLE IF NOT EXISTS syslog_events (
                ts          INTEGER,
                device_id   TEXT,
                facility    TEXT,
                severity    TEXT,
                mnemonic    TEXT,
                message     TEXT,
                fault_label TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_sdwan_ts ON sdwan_telemetry(ts);
            CREATE INDEX IF NOT EXISTS idx_syslog_ts ON syslog_events(ts);
        """)
        conn.commit()
        conn.close()

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)

    def _run(self):
        while self._running:
            ts = int(time.time())
            records, syslog_records = self._generate_telemetry(ts)
            self._store(records, syslog_records)
            time.sleep(self.interval_sec)

    def _generate_telemetry(self, ts: int):
        records = []
        syslog_records = []
        fault_label = self._current_fault_label()
        faults = FAULT_STATE.get_all()

        # Determine active fault types
        congestion_devices = set()
        down_devices = set()
        latency_drift_devices = set()
        bgp_flap_devices = set()
        policy_drift_devices = set()

        for f in faults.values():
            ftype = f.get("type", "")
            affected = f.get("affected_devices", [])
            if ftype == "congestion":
                congestion_devices.update(affected)
            elif ftype == "link_down":
                down_devices.update(affected)
            elif ftype == "latency_drift":
                latency_drift_devices.update(affected)
            elif ftype == "bgp_flap":
                bgp_flap_devices.update(affected)
            elif ftype == "policy_drift":
                policy_drift_devices.update(affected)

        for dev_id, edge in SDWAN_EDGES.items():
            state = self._edge_states[dev_id]

            for path_name, path in edge["paths"].items():
                base_lat  = path["base_latency_ms"]
                base_loss = path["base_loss_pct"]
                base_jit  = path["base_jitter_ms"]
                base_bw   = path["bw_mbps"]

                # Apply fault effects
                if dev_id in down_devices and path_name == "biz-internet":
                    latency = 9999.0
                    loss    = 100.0
                    jitter  = 9999.0
                    bw_util = 0.0
                elif dev_id in latency_drift_devices and path_name == "biz-internet":
                    drift = 45.0
                    latency = base_lat + drift + random.gauss(0, 3)
                    loss    = base_loss + random.uniform(0, 0.3)
                    jitter  = base_jit * 4 + random.gauss(0, 1)
                    bw_util = random.uniform(30, 60)
                elif dev_id in congestion_devices and path_name == "biz-internet":
                    latency = base_lat + random.uniform(20, 80)
                    loss    = base_loss + random.uniform(2, 8)
                    jitter  = base_jit + random.uniform(10, 40)
                    bw_util = random.uniform(85, 100)
                elif dev_id in bgp_flap_devices and path_name == "biz-internet":
                    latency = base_lat + random.uniform(0, 200)
                    loss    = random.uniform(0, 30)
                    jitter  = base_jit + random.uniform(0, 50)
                    bw_util = random.uniform(0, 60)
                else:
                    latency = max(0.5, base_lat + random.gauss(0, base_lat * 0.05))
                    loss    = max(0.0, base_loss + random.gauss(0, 0.005))
                    jitter  = max(0.1, base_jit + random.gauss(0, base_jit * 0.1))
                    bw_util = random.uniform(20, 75)

                latency = round(latency, 2)
                loss    = round(max(0.0, min(100.0, loss)), 3)
                jitter  = round(max(0.0, jitter), 3)
                bw_util = round(max(0.0, min(100.0, bw_util)), 1)

                # SLA evaluation
                sla_voice = int(_sla_score(latency, jitter, loss, SLA_THRESHOLDS["VOICE"]) > 0.5)
                sla_video = int(_sla_score(latency, jitter, loss, SLA_THRESHOLDS["VIDEO"]) > 0.5)
                sla_data  = int(_sla_score(latency, jitter, loss, SLA_THRESHOLDS["DATA"])  > 0.5)
                sla_score = round(_sla_score(latency, jitter, loss, SLA_THRESHOLDS["DATA"]), 3)

                # Path switch logic — only for biz-internet (active path evaluation)
                path_switched = 0
                switch_reason = None
                if path_name == "biz-internet":
                    was_active = state["active_path"] == "biz-internet"
                    sla_failed = not sla_voice and latency > 50
                    if was_active and sla_failed and not dev_id in down_devices:
                        # Failover to LTE
                        state["active_path"] = "lte-backup"
                        state["failover_count"] += 1
                        path_switched = 1
                        switch_reason = "voice_sla_breach" if not sla_voice else "latency_threshold"
                        # Emit syslog: path switch
                        syslog_records.append(self._syslog(ts, dev_id, "SDWAN", "WARNING",
                            "SDWAN-4-PATH_SWITCH",
                            f"Path switched from biz-internet to lte-backup "
                            f"(latency={latency}ms loss={loss}% jitter={jitter}ms)",
                            fault_label))
                    elif not was_active and latency < 50 and loss < 0.1:
                        # Recovery to primary
                        state["active_path"] = "biz-internet"
                        path_switched = 1
                        switch_reason = "primary_restored"
                        syslog_records.append(self._syslog(ts, dev_id, "SDWAN", "NOTICE",
                            "SDWAN-5-PATH_RESTORE",
                            f"Primary path biz-internet restored "
                            f"(latency={latency}ms loss={loss}%)",
                            fault_label))

                # Policy violation detection
                policy_violated = 0
                policy_active = "VOICE-PRIORITY"
                if dev_id in policy_drift_devices:
                    policy_violated = 1
                    policy_active = "DEGRADED-QOS"
                    syslog_records.append(self._syslog(ts, "hub-pe01", "QOS", "ERROR",
                        "QOS-3-POLICY_MISMATCH",
                        f"QoS policy mismatch detected on {dev_id}: "
                        f"EF class no longer priority-queued",
                        fault_label))

                records.append({
                    "ts":                 ts,
                    "controller_id":      edge["controller"],
                    "edge_device":        dev_id,
                    "site":               edge["site"],
                    "path_name":          path_name,
                    "active_path":        state["active_path"],
                    "path_switched":      path_switched,
                    "path_switch_reason": switch_reason,
                    "latency_ms":         latency,
                    "jitter_ms":          jitter,
                    "loss_pct":           loss,
                    "bw_utilization_pct": bw_util,
                    "sla_voice_met":      sla_voice,
                    "sla_video_met":      sla_video,
                    "sla_data_met":       sla_data,
                    "sla_score":          sla_score,
                    "app_policy_active":  policy_active,
                    "policy_violated":    policy_violated,
                    "failover_count":     state["failover_count"],
                    "fault_label":        fault_label,
                })

            # BGP syslog events for this edge
            if dev_id in bgp_flap_devices and random.random() < 0.4:
                syslog_records.append(self._syslog(ts, dev_id, "ROUTING", "ERROR",
                    "BGP-5-ADJCHANGE",
                    f"neighbor 10.255.0.1 Down BGP Notification sent: "
                    f"hold time expired",
                    fault_label))
            if dev_id in latency_drift_devices:
                syslog_records.append(self._syslog(ts, dev_id, "SDWAN", "WARNING",
                    "SDWAN-4-LATENCY_ALERT",
                    f"SLA latency threshold approaching on {dev_id}: "
                    f"RTT trending above 50ms",
                    fault_label))

        # Global syslog events for MPLS/OSPF faults
        for f in faults.values():
            if f.get("type") == "mpls_failure":
                for adev in f.get("affected_devices", []):
                    syslog_records.append(self._syslog(ts, adev, "MPLS", "CRITICAL",
                        "MPLS_LDP-3-SESSION_LIMIT",
                        f"LDP session to peer down: label distribution halted",
                        fault_label))
            if f.get("type") == "congestion":
                syslog_records.append(self._syslog(ts, "hub-pe01", "SYSTEM", "WARNING",
                    "QOS-4-TAIL_DROP",
                    f"BE class tail-drop active: interface utilization >85%",
                    fault_label))

        return records, syslog_records

    def _syslog(self, ts, device_id, facility, severity, mnemonic, message, fault_label):
        return {
            "ts":          ts,
            "device_id":   device_id,
            "facility":    facility,
            "severity":    severity,
            "mnemonic":    mnemonic,
            "message":     message,
            "fault_label": fault_label,
        }

    def _store(self, records: List[dict], syslog_records: List[dict]):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()

        c.executemany("""
            INSERT INTO sdwan_telemetry VALUES
            (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, [
            (r["ts"], r["controller_id"], r["edge_device"], r["site"],
             r["path_name"], r["active_path"], r["path_switched"],
             r["path_switch_reason"], r["latency_ms"], r["jitter_ms"],
             r["loss_pct"], r["bw_utilization_pct"],
             r["sla_voice_met"], r["sla_video_met"], r["sla_data_met"],
             r["sla_score"], r["app_policy_active"], r["policy_violated"],
             r["failover_count"], r["fault_label"])
            for r in records
        ])

        if syslog_records:
            c.executemany("""
                INSERT INTO syslog_events VALUES (?,?,?,?,?,?,?)
            """, [
                (r["ts"], r["device_id"], r["facility"], r["severity"],
                 r["mnemonic"], r["message"], r["fault_label"])
                for r in syslog_records
            ])

        conn.commit()
        conn.close()

    def get_recent_sdwan(self, seconds: int = 300) -> List[dict]:
        since = int(time.time()) - seconds
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute("""
            SELECT * FROM sdwan_telemetry
            WHERE ts > ?
            ORDER BY ts DESC LIMIT 500
        """, (since,))
        rows = [dict(r) for r in c.fetchall()]
        conn.close()
        return rows

    def get_recent_syslog(self, seconds: int = 300) -> List[dict]:
        since = int(time.time()) - seconds
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute("""
            SELECT * FROM syslog_events
            WHERE ts > ?
            ORDER BY ts DESC LIMIT 200
        """, (since,))
        rows = [dict(r) for r in c.fetchall()]
        conn.close()
        return rows

    def get_sla_summary(self, seconds: int = 300) -> dict:
        since = int(time.time()) - seconds
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("""
            SELECT edge_device,
                   AVG(sla_score)      AS avg_sla_score,
                   SUM(path_switched)  AS total_failovers,
                   AVG(sla_voice_met)  AS voice_sla_pct,
                   AVG(latency_ms)     AS avg_latency,
                   MAX(latency_ms)     AS max_latency,
                   AVG(loss_pct)       AS avg_loss
            FROM sdwan_telemetry
            WHERE ts > ?
            GROUP BY edge_device
        """, (since,))
        rows = {row[0]: {
            "avg_sla_score":   round(row[1] or 0, 3),
            "total_failovers": row[2] or 0,
            "voice_sla_pct":   round((row[3] or 0) * 100, 1),
            "avg_latency_ms":  round(row[4] or 0, 1),
            "max_latency_ms":  round(row[5] or 0, 1),
            "avg_loss_pct":    round(row[6] or 0, 3),
        } for row in c.fetchall()}
        conn.close()
        return rows

    def _current_fault_label(self) -> Optional[str]:
        faults = FAULT_STATE.get_all()
        if not faults:
            return None
        return ",".join(f.get("label", "FAULT") for f in faults.values())
