"""
netflow_generator.py — Synthetic NetFlow/IPFIX Flow Record Generator

Produces per-application flow records for the simulated topology,
providing application-layer traffic visibility that SNMP cannot.

Stream 3 of the PS13 air-gapped telemetry pipeline:
  NetFlow/IPFIX flow records and tunnel statistics

Generated every 30 seconds. Stored to SQLite flow_records table.
Fault-aware: drops voice/EF traffic during congestion, marks dropped flag.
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

# ── Application Flow Profiles ──────────────────────────────────────────────────

APP_PROFILES = [
    {
        "app": "VoIP-SIP",
        "protocol": 17,       # UDP
        "src_port_range": (10000, 20000),
        "dst_port": 5060,
        "dscp": 46,           # EF — expedited forwarding
        "priority": "CRITICAL",
        "base_flows_per_site": 8,    # concurrent calls
        "bytes_per_flow_30s": 72000, # ~80 Kbps per call, 30s window
        "peak_hours": (8, 20),
        "peak_multiplier": 2.0,
        "servers": ["172.16.0.10"],  # UC server in DC
    },
    {
        "app": "Video-Conference",
        "protocol": 17,       # UDP
        "src_port_range": (20000, 30000),
        "dst_port": 3478,
        "dscp": 34,           # AF41
        "priority": "HIGH",
        "base_flows_per_site": 3,
        "bytes_per_flow_30s": 3_750_000,  # ~1 Mbps per stream
        "peak_hours": (9, 18),
        "peak_multiplier": 3.0,
        "servers": ["172.16.0.11"],
    },
    {
        "app": "SAP-ERP",
        "protocol": 6,        # TCP
        "src_port_range": (1024, 65000),
        "dst_port": 3200,
        "dscp": 34,           # AF41
        "priority": "HIGH",
        "base_flows_per_site": 25,
        "bytes_per_flow_30s": 150_000,
        "peak_hours": (8, 19),
        "peak_multiplier": 2.5,
        "servers": ["172.16.0.20", "172.16.0.21"],
    },
    {
        "app": "Web-HTTPS",
        "protocol": 6,        # TCP
        "src_port_range": (1024, 65000),
        "dst_port": 443,
        "dscp": 18,           # AF21
        "priority": "MEDIUM",
        "base_flows_per_site": 60,
        "bytes_per_flow_30s": 80_000,
        "peak_hours": (7, 22),
        "peak_multiplier": 2.0,
        "servers": ["172.16.0.30"],
    },
    {
        "app": "DB-Replication",
        "protocol": 6,        # TCP
        "src_port_range": (1024, 65000),
        "dst_port": 5432,
        "dscp": 18,           # AF21
        "priority": "MEDIUM",
        "base_flows_per_site": 2,
        "bytes_per_flow_30s": 15_000_000,  # ~4 Mbps constant
        "peak_hours": (0, 24),
        "peak_multiplier": 1.0,
        "servers": ["172.16.0.40"],
    },
    {
        "app": "Backup-Transfer",
        "protocol": 6,        # TCP
        "src_port_range": (1024, 65000),
        "dst_port": 873,
        "dscp": 0,            # BE — best effort
        "priority": "LOW",
        "base_flows_per_site": 1,
        "bytes_per_flow_30s": 200_000_000,  # ~53 Mbps bursts at night
        "peak_hours": (0, 6),
        "peak_multiplier": 3.0,
        "servers": ["172.16.0.50"],
    },
]

# ── Site-to-IP mapping ─────────────────────────────────────────────────────────

SITE_SUBNETS = {
    "br1-ce01": ("10.1.1.", "BRANCH-1"),
    "br2-ce01": ("10.2.1.", "BRANCH-2"),
    "br3-ce01": ("10.3.1.", "BRANCH-3"),
    "hub-pe01": ("10.0.1.", "HUB"),
    "dc-pe01":  ("172.16.0.", "DC"),
}


def _random_ip(prefix: str) -> str:
    return f"{prefix}{random.randint(10, 250)}"


def _is_peak(hour: int, peak_hours: tuple) -> bool:
    start, end = peak_hours
    return start <= hour < end


# ── NetFlow Generator ──────────────────────────────────────────────────────────

class NetFlowGenerator:
    """
    Generates synthetic NetFlow/IPFIX flow records for all site-to-DC flows.

    Flow records are exported every 30 seconds per the standard NetFlow v9
    active timeout. Each record represents an aggregated flow (not per-packet).

    Fault awareness:
      - During CONGESTION: BE and AF21 flows are drop-marked
      - During LINK_DOWN: all flows from affected site are dropped
      - During POLICY_DRIFT: DSCP remarking detected (EF flows re-marked to BE)
      - All rows carry fault_label for ML ground-truth
    """

    def __init__(self, db_path: str = "data/telemetry_db/metrics.db",
                 interval_sec: float = 30.0):
        self.db_path = db_path
        self.interval_sec = interval_sec
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS flow_records (
                ts              INTEGER,
                device_id       TEXT,
                src_ip          TEXT,
                dst_ip          TEXT,
                src_port        INTEGER,
                dst_port        INTEGER,
                protocol        INTEGER,
                application     TEXT,
                dscp            INTEGER,
                bytes_in        INTEGER,
                packets_in      INTEGER,
                flow_duration_ms INTEGER,
                vrf             TEXT,
                src_site        TEXT,
                dst_site        TEXT,
                dropped         INTEGER DEFAULT 0,
                fault_label     TEXT
            )
        """)
        c.execute("""
            CREATE INDEX IF NOT EXISTS idx_flow_ts ON flow_records(ts)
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
            records = self._generate_flows(ts)
            self._store(records)
            time.sleep(self.interval_sec)

    def _generate_flows(self, ts: int) -> List[dict]:
        records = []
        hour = datetime.fromtimestamp(ts).hour
        fault_label = self._current_fault_label()
        faults = FAULT_STATE.get_all()

        # Determine active fault types
        congestion_devices = set()
        down_devices = set()
        policy_drift_devices = set()
        for f in faults.values():
            ftype = f.get("type", "")
            affected = f.get("affected_devices", [])
            if ftype == "congestion":
                congestion_devices.update(affected)
            elif ftype == "link_down":
                down_devices.update(affected)
            elif ftype == "policy_drift":
                policy_drift_devices.update(affected)

        # Generate flows for each branch site → DC
        for src_device, (src_prefix, src_site_name) in SITE_SUBNETS.items():
            if src_device == "dc-pe01" or src_device == "hub-pe01":
                continue  # DC is destination, hub is transit

            is_congested = src_device in congestion_devices or "hub-pe01" in congestion_devices
            is_down = src_device in down_devices
            is_policy_drifted = "hub-pe01" in policy_drift_devices

            for app in APP_PROFILES:
                peak = _is_peak(hour, app["peak_hours"])
                mult = app["peak_multiplier"] if peak else 1.0
                flow_count = max(1, int(app["base_flows_per_site"] * mult
                                        * random.uniform(0.8, 1.2)))

                for _ in range(flow_count):
                    src_ip = _random_ip(src_prefix)
                    dst_ip = random.choice(app["servers"])
                    src_port = random.randint(*app["src_port_range"])
                    bytes_val = int(app["bytes_per_flow_30s"] * random.uniform(0.7, 1.3))
                    packets_val = max(1, bytes_val // random.randint(500, 1400))
                    dscp = app["dscp"]

                    # Policy drift: EF traffic re-marked to BE
                    if is_policy_drifted and dscp == 46:
                        dscp = 0  # DSCP violation — voice treated as best-effort

                    # Drop determination
                    dropped = 0
                    if is_down:
                        dropped = 1  # Total blackhole
                    elif is_congested:
                        # BE always dropped during congestion
                        if dscp == 0:
                            dropped = 1 if random.random() < 0.95 else 0
                        # AF21 partially dropped
                        elif dscp == 18:
                            dropped = 1 if random.random() < 0.40 else 0
                        # AF41 slightly dropped
                        elif dscp == 34:
                            dropped = 1 if random.random() < 0.05 else 0
                        # EF (voice) protected — but if policy drifted, also dropped
                        elif dscp == 0 and is_policy_drifted:
                            dropped = 1 if random.random() < 0.80 else 0

                    record = {
                        "ts":               ts,
                        "device_id":        "hub-pe01",  # flow exporter
                        "src_ip":           src_ip,
                        "dst_ip":           dst_ip,
                        "src_port":         src_port,
                        "dst_port":         app["dst_port"],
                        "protocol":         app["protocol"],
                        "application":      app["app"],
                        "dscp":             dscp,
                        "bytes_in":         0 if is_down else bytes_val,
                        "packets_in":       0 if is_down else packets_val,
                        "flow_duration_ms": int(self.interval_sec * 1000),
                        "vrf":              "PROD",
                        "src_site":         src_site_name,
                        "dst_site":         "DC",
                        "dropped":          dropped,
                        "fault_label":      fault_label,
                    }
                    records.append(record)

        return records

    def _store(self, records: List[dict]):
        if not records:
            return
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.executemany("""
            INSERT INTO flow_records VALUES
            (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, [
            (r["ts"], r["device_id"], r["src_ip"], r["dst_ip"],
             r["src_port"], r["dst_port"], r["protocol"], r["application"],
             r["dscp"], r["bytes_in"], r["packets_in"], r["flow_duration_ms"],
             r["vrf"], r["src_site"], r["dst_site"], r["dropped"],
             r["fault_label"])
            for r in records
        ])
        conn.commit()
        conn.close()

    def get_recent_flows(self, seconds: int = 300) -> List[dict]:
        since = int(time.time()) - seconds
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute("""
            SELECT application,
                   SUM(bytes_in) AS total_bytes,
                   SUM(packets_in) AS total_packets,
                   SUM(dropped) AS total_dropped,
                   COUNT(*) AS flow_count,
                   AVG(dscp) AS avg_dscp
            FROM flow_records
            WHERE ts > ?
            GROUP BY application
            ORDER BY total_bytes DESC
        """, (since,))
        rows = [dict(r) for r in c.fetchall()]
        conn.close()
        return rows

    def get_voice_drop_rate(self, seconds: int = 300) -> float:
        """Returns fraction of EF (VoIP) flows that were dropped in the window."""
        since = int(time.time()) - seconds
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("""
            SELECT COUNT(*) as total,
                   SUM(dropped) as dropped
            FROM flow_records
            WHERE ts > ? AND dscp = 46
        """, (since,))
        row = c.fetchone()
        conn.close()
        if not row or row[0] == 0:
            return 0.0
        return row[1] / row[0]

    def _current_fault_label(self) -> Optional[str]:
        faults = FAULT_STATE.get_all()
        if not faults:
            return None
        return ",".join(f.get("label", "FAULT") for f in faults.values())
