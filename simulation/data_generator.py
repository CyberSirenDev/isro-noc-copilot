"""
data_generator.py — Synthetic Training Data Generator

Generates labeled historical telemetry datasets for ML model training.
Produces N hours of simulated data with injected faults at known timestamps.

Output: data/training/
  - interface_metrics.csv
  - latency_metrics.csv
  - tunnel_metrics.csv
  - fault_labels.csv
"""

import random
import math
import csv
import os
import json
import time
from datetime import datetime, timedelta
from typing import List, Dict, Tuple

# Ensure output directory exists
os.makedirs("data/training", exist_ok=True)

# ── Configuration ─────────────────────────────────────────────────────────────

DEVICES = ["br1-ce01", "br2-ce01", "br3-ce01", "hub-pe01", "dc-p01", "dc-pe01"]
INTERFACES = {
    "br1-ce01": ["GigabitEthernet0/0", "GigabitEthernet0/1"],
    "br2-ce01": ["GigabitEthernet0/0", "GigabitEthernet0/1"],
    "br3-ce01": ["GigabitEthernet0/0", "GigabitEthernet0/1"],
    "hub-pe01": ["GigabitEthernet0/1", "GigabitEthernet0/2", "GigabitEthernet0/3", "GigabitEthernet1/0"],
    "dc-p01":   ["GigabitEthernet0/0", "GigabitEthernet0/1"],
    "dc-pe01":  ["GigabitEthernet0/0"],
}
BANDWIDTH_MBPS = {
    "br1-ce01": 100, "br2-ce01": 100, "br3-ce01": 100,
    "hub-pe01": 1000, "dc-p01": 10000, "dc-pe01": 10000,
}
LATENCY_PAIRS = [
    ("br1-ce01", "hub-pe01", 5.2, 0.4),
    ("br2-ce01", "hub-pe01", 8.7, 0.8),
    ("br3-ce01", "hub-pe01", 12.1, 1.2),
    ("hub-pe01", "dc-p01",   2.1, 0.2),
]
TUNNELS = [
    ("tunnel-br1-hub", "br1-ce01", "hub-pe01"),
    ("tunnel-br2-hub", "br2-ce01", "hub-pe01"),
    ("tunnel-br3-hub", "br3-ce01", "hub-pe01"),
]

FAULT_SCENARIOS = [
    {
        "label": "PROGRESSIVE_CONGESTION",
        "type": "congestion",
        "affected_device": "br2-ce01",
        "duration_steps": 90,     # 15 min at 10s intervals
        "buildup_steps": 60,      # 10 min buildup (precursor window)
    },
    {
        "label": "BGP_ROUTE_FLAP",
        "type": "bgp_flap",
        "affected_device": "br3-ce01",
        "duration_steps": 30,
        "buildup_steps": 5,
    },
    {
        "label": "MPLS_UNDERLAY_FAILURE",
        "type": "mpls_failure",
        "affected_device": "hub-pe01",
        "duration_steps": 60,
        "buildup_steps": 10,
    },
    {
        "label": "LATENCY_DRIFT",
        "type": "latency_drift",
        "affected_device": "br1-ce01",
        "duration_steps": 120,
        "buildup_steps": 80,
    },
    {
        "label": "POLICY_DRIFT",
        "type": "policy_drift",
        "affected_device": "hub-pe01",
        "duration_steps": 60,
        "buildup_steps": 20,
    },
    {
        "label": "TUNNEL_DEGRADATION",
        "type": "tunnel_degrade",
        "affected_device": "br1-ce01",
        "duration_steps": 75,
        "buildup_steps": 25,
    },
    {
        "label": "NORMAL",
        "type": None,
        "affected_device": None,
        "duration_steps": 0,
        "buildup_steps": 0,
    },
]

# Precursor label mapping — the buildup window before a fault fires
PRECURSOR_LABEL_MAP = {
    "PROGRESSIVE_CONGESTION": "PROGRESSIVE_CONGESTION",  # use same label: buildup IS the precursor
    "LATENCY_DRIFT":          "LATENCY_DRIFT",
    "BGP_ROUTE_FLAP":         "BGP_ROUTE_FLAP",
    "MPLS_UNDERLAY_FAILURE":  "MPLS_UNDERLAY_FAILURE",
    "POLICY_DRIFT":           "POLICY_DRIFT",
    "TUNNEL_DEGRADATION":     "TUNNEL_DEGRADATION",
}


# ── Generator ─────────────────────────────────────────────────────────────────

def noise(sigma=0.02):
    return random.gauss(0, sigma)

def traffic_util(hour: int, device: str, bw_mbps: int, congestion_factor: float = 1.0) -> float:
    peak_hours = {"br1-ce01": (9,18), "br2-ce01": (8,20), "br3-ce01": (9,17),
                  "hub-pe01": (7,22), "dc-p01": (0,24), "dc-pe01": (0,24)}
    peak_mbps  = {"br1-ce01": 45, "br2-ce01": 65, "br3-ce01": 30,
                  "hub-pe01": 180, "dc-p01": 500, "dc-pe01": 450}
    base_mbps  = {"br1-ce01": 8, "br2-ce01": 12, "br3-ce01": 5,
                  "hub-pe01": 35, "dc-p01": 80, "dc-pe01": 70}

    ph = peak_hours.get(device, (9, 18))
    peak = peak_mbps.get(device, 50)
    base = base_mbps.get(device, 10)

    if ph[0] <= hour < ph[1]:
        t = (hour - ph[0]) / (ph[1] - ph[0])
        mbps = base + (peak - base) * math.sin(math.pi * t)
    else:
        mbps = base

    util = (mbps * congestion_factor) / bw_mbps
    return max(0.0, min(0.99, util + noise(0.03)))


def generate_dataset(hours: int = 72, interval_sec: int = 10):
    """Generate `hours` hours of telemetry at `interval_sec` intervals."""
    steps = (hours * 3600) // interval_sec
    start_ts = int(time.time()) - (steps * interval_sec)

    # Inject each fault scenario multiple times to balance the dataset
    # Target: ~300+ labeled fault windows per class (vs previous 12/class)
    fault_windows = []
    REPEATS_PER_FAULT = 5
    active_scenarios = [s for s in FAULT_SCENARIOS if s["label"] != "NORMAL"]

    for i, scenario in enumerate(active_scenarios):
        for rep in range(REPEATS_PER_FAULT):
            # Distribute evenly across the timeline with small jitter
            base_frac = (i * REPEATS_PER_FAULT + rep) / (len(active_scenarios) * REPEATS_PER_FAULT)
            inject_step = int(steps * base_frac) + random.randint(0, int(steps * 0.03))
            end_step = inject_step + scenario["duration_steps"]
            if end_step < steps:
                fault_windows.append((inject_step, end_step, scenario))

    # Sort by start time so iteration is orderly
    fault_windows.sort(key=lambda x: x[0])

    print(f"Generating {steps} steps ({hours}h) of telemetry data...")
    print(f"  Fault windows scheduled: {len(fault_windows)} "
          f"across {len(active_scenarios)} fault types x {REPEATS_PER_FAULT} reps")

    if_rows = []
    lat_rows = []
    tun_rows = []
    label_rows = []
    bgp_rows = []

    for step in range(steps):
        ts = start_ts + step * interval_sec
        dt = datetime.fromtimestamp(ts)
        hour = dt.hour

        # Determine active fault and intensity
        active_fault = None
        fault_intensity = 0.0
        for (fstart, fend, fscenario) in fault_windows:
            if fstart <= step < fend:
                active_fault = fscenario
                elapsed = step - fstart
                buildup = fscenario["buildup_steps"]
                if elapsed < buildup:

                    fault_intensity = elapsed / buildup
                else:
                    fault_intensity = 1.0
                break

        fault_label = active_fault["label"] if active_fault else "NORMAL"

        # Interface metrics
        for device in DEVICES:
            for intf in INTERFACES.get(device, []):
                bw = BANDWIDTH_MBPS.get(device, 100)
                congestion = 1.0
                if (active_fault and active_fault.get("affected_device") == device
                        and active_fault["type"] == "congestion"):
                    congestion = 1.0 + fault_intensity * 3.5
                # POLICY_DRIFT: moderate congestion on hub due to QoS misconfiguration
                if (active_fault and active_fault["type"] == "policy_drift"
                        and device == "hub-pe01"):
                    congestion = 1.0 + fault_intensity * 1.5

                util_out = traffic_util(hour, device, bw, congestion)
                util_in  = util_out * 0.7 + noise(0.02)
                util_in  = max(0.0, min(1.0, util_in))

                loss_pct = 0.0
                if (active_fault and active_fault["type"] == "mpls_failure"
                        and active_fault.get("affected_device") in [device, "hub-pe01"]):
                    loss_pct = fault_intensity * 15.0
                elif (active_fault and active_fault["type"] == "tunnel_degrade"
                        and active_fault.get("affected_device") == device):
                    loss_pct = fault_intensity * 8.0

                if_rows.append({
                    "ts": ts, "device_id": device, "interface": intf,
                    "util_out_pct": round(util_out * 100, 2),
                    "util_in_pct":  round(util_in * 100, 2),
                    "util_out_bps": round(util_out * bw * 1e6, 0),
                    "util_in_bps":  round(util_in * bw * 1e6, 0),
                    "drops": max(0, int((util_out - 0.85) * bw * 1e6 / 1500)) if util_out > 0.85 else 0,
                    "fault_label": fault_label,
                })

        # Latency metrics
        for (src, dst, base_rtt, base_jitter) in LATENCY_PAIRS:
            rtt = base_rtt
            jitter = base_jitter
            loss = 0.0
            if active_fault:
                if active_fault["type"] == "latency_drift" and active_fault["affected_device"] == src:
                    rtt += fault_intensity * 80.0  # up to +80ms drift
                    jitter *= (1 + fault_intensity * 5)
                elif active_fault["type"] in ("mpls_failure", "congestion"):
                    rtt += fault_intensity * 25.0
                    loss = fault_intensity * 5.0
                elif active_fault["type"] == "policy_drift":
                    # QoS misconfiguration causes jitter increase on voice paths
                    jitter *= (1 + fault_intensity * 3)
                    rtt += fault_intensity * 10.0
                elif active_fault["type"] == "tunnel_degrade" and active_fault["affected_device"] == src:
                    loss = fault_intensity * 12.0
                    jitter *= (1 + fault_intensity * 4)
            rtt = max(0.1, rtt + noise(base_jitter))
            jitter = max(0.0, jitter + abs(noise(0.1)))
            lat_rows.append({
                "ts": ts, "src_device": src, "dst_device": dst,
                "rtt_ms": round(rtt, 3), "jitter_ms": round(jitter, 3),
                "packet_loss_pct": round(loss, 3),
                "fault_label": fault_label,
            })

        # Tunnel metrics
        for (tid, src, dst) in TUNNELS:
            state = "UP"
            loss = random.uniform(0, 0.1)
            jitter = random.uniform(0.2, 1.0)
            if active_fault:
                if active_fault["type"] in ("mpls_failure", "congestion"):
                    if active_fault["affected_device"] in [src, "hub-pe01"]:
                        loss = fault_intensity * 15.0
                        jitter = 5 + fault_intensity * 50
                        state = "DEGRADED" if fault_intensity > 0.3 else "UP"
                elif active_fault["type"] == "tunnel_degrade" and active_fault["affected_device"] == src:
                    loss = fault_intensity * 20.0
                    jitter = 8 + fault_intensity * 60
                    state = "DEGRADED" if fault_intensity > 0.2 else "UP"
            tun_rows.append({
                "ts": ts, "tunnel_id": tid, "src_device": src, "dst_device": dst,
                "state": state, "packet_loss_pct": round(loss, 3),
                "jitter_ms": round(jitter, 3),
                "sa_age_sec": (step % 3600),
                "fault_label": fault_label,
            })

        # BGP state
        bgp_state = "ESTABLISHED"
        if (active_fault and active_fault["type"] == "bgp_flap"
                and active_fault["affected_device"] == "br3-ce01"):
            bgp_state = random.choice(["ESTABLISHED", "IDLE", "ACTIVE"]) \
                if fault_intensity > 0.5 else "ESTABLISHED"
        bgp_rows.append({
            "ts": ts, "device_id": "br3-ce01", "bgp_state": bgp_state,
            "route_count": max(0, 48 - (10 if bgp_state != "ESTABLISHED" else 0)),
            "fault_label": fault_label,
        })

        label_rows.append({"ts": ts, "fault_label": fault_label,
                           "fault_type": active_fault["type"] if active_fault else "None",
                           "fault_intensity": round(fault_intensity, 3)})

        if step % 1000 == 0:
            print(f"  Step {step}/{steps} ({step*100//steps}%) — fault: {fault_label}")

    # Write CSVs
    _write_csv("data/training/interface_metrics.csv", if_rows)
    _write_csv("data/training/latency_metrics.csv", lat_rows)
    _write_csv("data/training/tunnel_metrics.csv", tun_rows)
    _write_csv("data/training/bgp_metrics.csv", bgp_rows)
    _write_csv("data/training/fault_labels.csv", label_rows)

    print(f"\nDataset generated:")
    print(f"  Interface records: {len(if_rows):,}")
    print(f"  Latency records:   {len(lat_rows):,}")
    print(f"  Tunnel records:    {len(tun_rows):,}")
    print(f"  BGP records:       {len(bgp_rows):,}")
    print(f"  Fault labels:      {len(label_rows):,}")
    print(f"\nSaved to data/training/")


def _write_csv(path: str, rows: List[dict]):
    if not rows:
        return
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    import sys
    hours = int(sys.argv[1]) if len(sys.argv) > 1 else 72
    generate_dataset(hours=hours)
