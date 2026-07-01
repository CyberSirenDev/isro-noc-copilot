"""
fault_injector.py — Fault Scenario Orchestrator

Provides programmatic injection of realistic network fault scenarios
into the simulation with ground-truth labels for ML training.

Scenarios:
  1. progressive_congestion     — slow buildup on hub-spoke link
  2. bgp_route_flap             — BGP flapping with route cascade
  3. mpls_underlay_failure      — intermittent MPLS underlay with tunnel impact
  4. policy_drift               — controller misconfiguration / QoS drift
  5. latency_drift              — gradual RTT increase on branch links
  6. tunnel_rekey_anomaly       — IPSec rekey delays and packet loss
"""

import time
import threading
import json
import sqlite3
import subprocess
from typing import Optional, Dict, Any
from simulation.telemetry_simulator import FAULT_STATE
from simulation.event_bus import get_event_bus

# ── Fault Scenario Definitions ────────────────────────────────────────────────

class FaultScenario:
    """Base class for all fault scenarios."""
    
    label: str = "GENERIC_FAULT"
    description: str = ""
    
    def inject(self):
        raise NotImplementedError
    
    def clear(self):
        raise NotImplementedError


class ProgressiveCongestionScenario(FaultScenario):
    """
    Scenario 1: Progressive congestion buildup on BRANCH-2 → HUB link.
    
    Simulates gradual traffic increase over 15 minutes, reaching
    saturation at ~95% utilization. Provides ~10-12 min prediction window.
    """
    label = "PROGRESSIVE_CONGESTION"
    description = "Progressive congestion buildup on br2-ce01 → hub-pe01 link"

    def __init__(self, buildup_duration_sec: int = 900):
        self.buildup_duration_sec = buildup_duration_sec
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

    def inject(self):
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        start = time.time()
        print(f"[FAULT] {self.label}: Starting progressive congestion (duration={self.buildup_duration_sec}s)")
        while not self._stop_event.is_set():
            elapsed = time.time() - start
            if elapsed >= self.buildup_duration_sec:
                break
            # Sigmoid buildup: starts slow, accelerates, then plateaus
            t = elapsed / self.buildup_duration_sec
            buildup = 1.0 + 3.5 * (1 / (1 + pow(2.718, -10 * (t - 0.5))))
            FAULT_STATE.inject("congestion_br2", {
                "type": "congestion",
                "label": self.label,
                "affected_devices": ["br2-ce01", "hub-pe01"],
                "affected_links": ["br2-ce01:GigabitEthernet0/0--hub-pe01:GigabitEthernet0/2"],
                "buildup_factor": buildup,
                "elapsed_sec": elapsed,
                "reason": f"Traffic surge phase {int(t*100)}%",
            })
            
            # Docker Containerlab Real Fault (tc token bucket filter to simulate congestion drop)
            loss_pct = int((buildup - 1.0) * 10)
            if loss_pct > 0:
                try:
                    subprocess.run(["docker", "exec", "clab-isro-noc-simulator-br2-ce01", "tc", "qdisc", "replace", "dev", "eth1", "root", "netem", "loss", f"{loss_pct}%"], check=False, capture_output=True)
                except FileNotFoundError:
                    pass
            
            time.sleep(5)
        print(f"[FAULT] {self.label}: Peak congestion reached — holding")
        self._stop_event.wait()

    def clear(self):
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=3)
        FAULT_STATE.clear("congestion_br2")
        try:
            subprocess.run(["docker", "exec", "clab-isro-noc-simulator-br2-ce01", "tc", "qdisc", "del", "dev", "eth1", "root"], check=False, capture_output=True)
        except FileNotFoundError:
            pass
        print(f"[FAULT] {self.label}: Cleared")


class BGPRouteFlapScenario(FaultScenario):
    """
    Scenario 2: BGP route flapping on BRANCH-3 with downstream reroute cascade.
    
    Simulates BGP session instability → route withdrawal/readvertisement cycle
    → traffic blackholing on VPN-CORP for 30–60 seconds per flap.
    """
    label = "BGP_ROUTE_FLAP"
    description = "BGP route flap on br3-ce01 with downstream reroute cascade"

    def __init__(self, num_flaps: int = 5, flap_interval_sec: int = 60):
        self.num_flaps = num_flaps
        self.flap_interval_sec = flap_interval_sec
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

    def inject(self):
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        print(f"[FAULT] {self.label}: Starting BGP flap scenario ({self.num_flaps} flaps)")
        for i in range(self.num_flaps):
            if self._stop_event.is_set():
                break
            print(f"[FAULT] {self.label}: Flap {i+1}/{self.num_flaps}")
            FAULT_STATE.inject("bgp_flap_br3", {
                "type": "bgp_flap",
                "label": self.label,
                "affected_devices": ["br3-ce01"],
                "affected_links": [],
                "flap_prob": 0.6,
                "reason": f"BGP KEEPALIVE timeout (flap {i+1})",
            })
            # Real Docker BGP Shutdown
            try:
                subprocess.run(["docker", "exec", "clab-isro-noc-simulator-br3-ce01", "vtysh", "-c", "conf t", "-c", "router bgp 65000", "-c", "neighbor 172.16.3.1 shutdown"], check=False, capture_output=True)
            except FileNotFoundError:
                pass
                
            time.sleep(30)  # Flap active 30s
            
            FAULT_STATE.clear("bgp_flap_br3")
            # Real Docker BGP No Shutdown
            try:
                subprocess.run(["docker", "exec", "clab-isro-noc-simulator-br3-ce01", "vtysh", "-c", "conf t", "-c", "router bgp 65000", "-c", "no neighbor 172.16.3.1 shutdown"], check=False, capture_output=True)
            except FileNotFoundError:
                pass
            time.sleep(max(10, self.flap_interval_sec - 30))  # Recovery window

    def clear(self):
        self._stop_event.set()
        FAULT_STATE.clear("bgp_flap_br3")
        print(f"[FAULT] {self.label}: Cleared")


class MPLSUnderlayFailureScenario(FaultScenario):
    """
    Scenario 3: Intermittent MPLS underlay failure on HUB→DC link.
    
    Simulates MPLS label switching failures → tunnel degradation
    → packet loss progression on all branch VPNs.
    """
    label = "MPLS_UNDERLAY_FAILURE"
    description = "Intermittent MPLS underlay failure with IPSec tunnel degradation"

    def inject(self):
        print(f"[FAULT] {self.label}: Injecting MPLS underlay + tunnel degradation")
        FAULT_STATE.inject("mpls_failure_hub_dc", {
            "type": "mpls_failure",
            "label": self.label,
            "affected_devices": ["hub-pe01", "dc-p01"],
            "affected_links": ["hub-pe01:GigabitEthernet1/0--dc-p01:GigabitEthernet0/0"],
            "reason": "MPLS label distribution protocol failure",
        })
        FAULT_STATE.inject("tunnel_degraded_br1", {
            "type": "tunnel_degraded",
            "label": self.label,
            "affected_devices": ["br1-ce01"],
            "affected_links": [],
            "loss_pct": 8.5,
            "reason": "IPSec tunnel degraded due to underlay failure",
        })
        FAULT_STATE.inject("tunnel_degraded_br2", {
            "type": "tunnel_degraded",
            "label": self.label,
            "affected_devices": ["br2-ce01"],
            "affected_links": [],
            "loss_pct": 12.0,
            "reason": "IPSec tunnel degraded due to underlay failure",
        })
        
        # Real Docker Link Failure
        try:
            subprocess.run(["docker", "exec", "clab-isro-noc-simulator-hub-pe01", "ip", "link", "set", "eth4", "down"], check=False, capture_output=True)
        except FileNotFoundError:
            pass

    def clear(self):
        for fid in ["mpls_failure_hub_dc", "tunnel_degraded_br1", "tunnel_degraded_br2"]:
            FAULT_STATE.clear(fid)
            
        try:
            subprocess.run(["docker", "exec", "clab-isro-noc-simulator-hub-pe01", "ip", "link", "set", "eth4", "up"], check=False, capture_output=True)
        except FileNotFoundError:
            pass
            
        print(f"[FAULT] {self.label}: Cleared")


class PolicyDriftScenario(FaultScenario):
    """
    Scenario 4: SD-WAN controller misconfiguration leading to QoS policy drift.
    
    Simulates controller pushing incorrect QoS policy → EF queue drops,
    voice quality degradation, priority inversion.
    """
    label = "POLICY_DRIFT"
    description = "SD-WAN controller misconfiguration causing QoS policy drift"

    def inject(self):
        print(f"[FAULT] {self.label}: Injecting QoS policy drift on hub-pe01")
        FAULT_STATE.inject("policy_drift_hub", {
            "type": "policy_drift",
            "label": self.label,
            "affected_devices": ["hub-pe01"],
            "affected_links": [],
            "reason": "Controller pushed incorrect DSCP remarking policy",
        })

    def clear(self):
        FAULT_STATE.clear("policy_drift_hub")
        print(f"[FAULT] {self.label}: Cleared")


class SDWANControllerCascadeScenario(FaultScenario):
    """
    Scenario 6: Complex SD-WAN controller misconfiguration cascade.
    
    Simulates a centralized controller pushing a corrupted template that causes:
    1. QoS policy drift (massive packet loss on Hub).
    2. Routing instability (BGP sessions to Branch 2 and 3 drop).
    3. Traffic asymmetry and blackholing.
    """
    label = "SDWAN_CONTROLLER_CASCADE"
    description = "Controller misconfiguration causing cascading QoS and routing failures"
    
    def inject(self):
        print(f"[FAULT] {self.label}: Injecting SD-WAN controller corrupted template...")
        
        # Inject simulated state
        FAULT_STATE.inject("sdwan_cascade_qos", {
            "type": "policy_drift",
            "label": self.label,
            "affected_devices": ["hub-pe01"],
            "reason": "Corrupted SD-WAN QoS template pushed by controller",
            "loss_pct": 50.0
        })
        FAULT_STATE.inject("sdwan_cascade_routing", {
            "type": "bgp_flap",
            "label": self.label,
            "affected_devices": ["hub-pe01", "br2-ce01", "br3-ce01"],
            "reason": "Corrupted SD-WAN route-map dropping overlay BGP sessions"
        })
        
        # Inject real physical network faults via Docker
        try:
            # 1. Corrupt QoS (massive packet loss on hub interfaces)
            subprocess.run(["docker", "exec", "clab-isro-noc-simulator-hub-pe01", "tc", "qdisc", "replace", "dev", "eth1", "root", "netem", "loss", "45%"], check=False, capture_output=True)
            subprocess.run(["docker", "exec", "clab-isro-noc-simulator-hub-pe01", "tc", "qdisc", "replace", "dev", "eth2", "root", "netem", "loss", "45%"], check=False, capture_output=True)
            
            # 2. Corrupt Routing (shutdown BGP to branches)
            subprocess.run(["docker", "exec", "clab-isro-noc-simulator-hub-pe01", "vtysh", "-c", "conf t", "-c", "router bgp 65000", "-c", "neighbor 172.16.2.1 shutdown"], check=False, capture_output=True)
            subprocess.run(["docker", "exec", "clab-isro-noc-simulator-hub-pe01", "vtysh", "-c", "conf t", "-c", "router bgp 65000", "-c", "neighbor 172.16.3.1 shutdown"], check=False, capture_output=True)
        except Exception as e:
            print(f"[FAULT] Docker execution failed: {e}")

    def clear(self):
        FAULT_STATE.clear("sdwan_cascade_qos")
        FAULT_STATE.clear("sdwan_cascade_routing")
        try:
            subprocess.run(["docker", "exec", "clab-isro-noc-simulator-hub-pe01", "tc", "qdisc", "del", "dev", "eth1", "root"], check=False, capture_output=True)
            subprocess.run(["docker", "exec", "clab-isro-noc-simulator-hub-pe01", "tc", "qdisc", "del", "dev", "eth2", "root"], check=False, capture_output=True)
            subprocess.run(["docker", "exec", "clab-isro-noc-simulator-hub-pe01", "vtysh", "-c", "conf t", "-c", "router bgp 65000", "-c", "no neighbor 172.16.2.1 shutdown"], check=False, capture_output=True)
            subprocess.run(["docker", "exec", "clab-isro-noc-simulator-hub-pe01", "vtysh", "-c", "conf t", "-c", "router bgp 65000", "-c", "no neighbor 172.16.3.1 shutdown"], check=False, capture_output=True)
        except Exception:
            pass
        print(f"[FAULT] {self.label}: Cleared")


class LatencyDriftScenario(FaultScenario):
    """
    Scenario 5: Gradual latency drift on BRANCH-1 link (pre-cursor to failure).
    """
    label = "LATENCY_DRIFT"
    description = "Progressive latency drift on branch link (congestion precursor)"

    def inject(self):
        FAULT_STATE.inject("latency_drift_br1", {
            "type": "latency_drift",
            "label": self.label,
            "affected_devices": ["br1-ce01"],
            "affected_links": [],
            "drift_ms": 45.0,
            "reason": "Upstream provider QoS degradation",
        })

    def clear(self):
        FAULT_STATE.clear("latency_drift_br1")

class DynamicChaosScenario(FaultScenario):
    """
    Dynamic AI-powered network chaos engineering scenario.
    """
    label = "DYNAMIC_CHAOS"
    description = "Dynamic AI-generated failure scenario"
    
    def inject_dynamic(self, location: str = "hub-pe01", failure: str = "Multivariate Anomaly", duration: int = 60, expected: str = "Anomaly"):
        self.label = f"CHAOS_{failure.upper().replace(' ', '_')}"
        self.description = f"Chaos: {failure} at {location} for {duration}s"
        print(f"[FAULT] DYNAMIC: Injecting {failure} at {location} for {duration}s")
        FAULT_STATE.inject("dynamic_chaos", {
            "type": "chaos",
            "label": self.label,
            "affected_devices": [location],
            "affected_links": [],
            "reason": f"AI Scenario Generator: {failure}",
        })
        
    def inject(self):
        self.inject_dynamic("unknown", "unknown", 60, "unknown")

    def clear(self):
        FAULT_STATE.clear("dynamic_chaos")
        print(f"[FAULT] DYNAMIC: Cleared")

# ── Scenario Registry ─────────────────────────────────────────────────────────

SCENARIOS: Dict[str, FaultScenario] = {
    "progressive_congestion": ProgressiveCongestionScenario(),
    "bgp_route_flap":         BGPRouteFlapScenario(),
    "mpls_underlay_failure":  MPLSUnderlayFailureScenario(),
    "policy_drift":           PolicyDriftScenario(),
    "sdwan_controller_cascade": SDWANControllerCascadeScenario(),
    "latency_drift":          LatencyDriftScenario(),
    "dynamic_chaos":          DynamicChaosScenario(),
}

class FaultInjector:
    """
    Main fault injection controller.
    Supports single scenario injection, scheduled scenarios, and automatic clearing.
    """
    
    def __init__(self, db_path: str = "data/telemetry_db/metrics.db"):
        self.db_path = db_path
        self._active: Dict[str, FaultScenario] = {}
        self._log: list = []

    def inject(self, scenario_name: str, auto_clear_sec: Optional[int] = None, **kwargs):
        if scenario_name not in SCENARIOS:
            raise ValueError(f"Unknown scenario: {scenario_name}. "
                             f"Available: {list(SCENARIOS.keys())}")
        scenario = SCENARIOS[scenario_name]
        self._active[scenario_name] = scenario
        
        if scenario_name == "dynamic_chaos":
            scenario.inject_dynamic(**kwargs)
        else:
            scenario.inject()
            
        self._log.append({
            "ts": int(time.time()),
            "action": "inject",
            "scenario": scenario_name,
            "label": scenario.label,
        })
        self._record_event(scenario_name, "INJECT", scenario.label)
        
        get_event_bus().publish("fault.injected", {"scenario": scenario_name, "label": scenario.label})
        
        if auto_clear_sec:
            t = threading.Timer(auto_clear_sec, lambda: self.clear(scenario_name))
            t.daemon = True
            t.start()

    def clear(self, scenario_name: str):
        if scenario_name in self._active:
            self._active[scenario_name].clear()
            del self._active[scenario_name]
            self._log.append({
                "ts": int(time.time()),
                "action": "clear",
                "scenario": scenario_name,
            })
            self._record_event(scenario_name, "CLEAR", "NORMAL")
            get_event_bus().publish("fault.cleared", {"scenario": scenario_name})

    def clear_all(self):
        for name in list(self._active.keys()):
            self.clear(name)

    def get_active_faults(self) -> list:
        return [{"name": k, "label": v.label, "description": v.description}
                for k, v in self._active.items()]

    def _record_event(self, scenario: str, action: str, label: str):
        """Record fault injection event to DB for ground-truth labeling and to a log file."""
        import os
        from datetime import datetime
        try:
            conn = sqlite3.connect(self.db_path)
            c = conn.cursor()
            c.execute("""CREATE TABLE IF NOT EXISTS fault_events
                         (ts INTEGER, scenario TEXT, action TEXT, label TEXT)""")
            c.execute("INSERT INTO fault_events VALUES (?,?,?,?)",
                      (int(time.time()), scenario, action, label))
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"[FAULT] Warning: Could not record fault event to DB: {e}")
            
        try:
            os.makedirs("logs", exist_ok=True)
            with open("logs/fault_injections.log", "a", encoding="utf-8") as f:
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                f.write(f"[{now_str}] Action: {action.upper()} | Scenario: {scenario} | Label: {label}\n")
        except Exception as e:
            print(f"[FAULT] Warning: Could not write to log file: {e}")

    def get_log(self) -> list:
        return self._log


if __name__ == "__main__":
    """Demo: inject and clear all scenarios."""
    injector = FaultInjector()
    print("Available scenarios:", list(SCENARIOS.keys()))
    
    print("\nInjecting progressive_congestion for 30s...")
    injector.inject("progressive_congestion", auto_clear_sec=30)
    time.sleep(35)
    
    print("\nInjecting bgp_route_flap...")
    injector.inject("bgp_route_flap", auto_clear_sec=10)
    time.sleep(15)
    
    print("\nAll faults cleared. Log:", json.dumps(injector.get_log(), indent=2))
