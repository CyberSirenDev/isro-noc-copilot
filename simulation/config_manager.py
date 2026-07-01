"""
config_manager.py - Configuration Drift and Intelligence
"""

import copy
from typing import Dict, Any, List

class ConfigManager:
    def __init__(self):
        self.baselines = self._generate_baselines()
        self.current_configs = copy.deepcopy(self.baselines)
        self.drift_history = []

    def _generate_baselines(self) -> Dict[str, Any]:
        baselines = {}
        try:
            from simulation.topology import get_topology
            topo = get_topology()
            for dev_id, dev in topo.devices.items():
                is_hub = "HUB" in dev.role.upper() or "P" in dev.role.upper()
                neighbors = []
                # simple neighbor mock
                for link in topo.links.values():
                    if link.src_device == dev_id:
                        neighbors.append(f"172.16.{len(neighbors)+1}.2")
                
                baselines[dev_id] = {
                    "qos_policy": {
                        "class_EF": {"priority": True, "bandwidth_pct": 30 if is_hub else 30},
                        "class_AF41": {"bandwidth_pct": 25},
                        "class_BE": {"bandwidth_pct": 25}
                    },
                    "bgp": {"asn": 65000, "neighbors": neighbors if neighbors else ["172.16.1.1"]}
                }
        except Exception:
            pass
        return baselines

    def simulate_drift(self, device_id: str, changes: dict):
        if device_id in self.current_configs:
            for k, v in changes.items():
                if isinstance(v, dict) and k in self.current_configs[device_id]:
                    self.current_configs[device_id][k].update(v)
                else:
                    self.current_configs[device_id][k] = v

    def get_drift(self, device_id: str) -> Dict[str, Any]:
        from simulation.telemetry_simulator import FAULT_STATE
        if device_id not in self.baselines:
            return {"error": "Device not found"}
        
        # Reset current configs to baseline to clear old drifts
        self.current_configs[device_id] = copy.deepcopy(self.baselines[device_id])
        
        # Dynamically apply config drift based on active faults
        fault = FAULT_STATE.is_device_affected(device_id)
        if fault:
            f_type = fault.get("type", "")
            if f_type == "congestion":
                self.current_configs[device_id]["qos_policy"]["class_EF"]["bandwidth_pct"] = 10
            elif f_type == "bgp_flap":
                self.current_configs[device_id]["bgp"]["asn"] = 65001 # Wrong ASN
            elif f_type == "chaos":
                self.current_configs[device_id]["qos_policy"]["class_EF"]["priority"] = False
                self.current_configs[device_id]["bgp"]["neighbors"] = []

        base = self.baselines[device_id]
        curr = self.current_configs[device_id]
        
        diffs = []
        risk_score = 0
        drift_details = {}
        
        # Simple diffing logic for qos_policy
        if "qos_policy" in base and "qos_policy" in curr:
            qos_exp = {}
            qos_act = {}
            for cls_name, cls_cfg in base["qos_policy"].items():
                if cls_name in curr["qos_policy"]:
                    for k, v in cls_cfg.items():
                        c_v = curr["qos_policy"][cls_name].get(k)
                        if c_v != v:
                            diffs.append(f"QoS {cls_name} {k} changed: {v} -> {c_v}")
                            risk_score += 40 if k == "priority" else 15
                            if cls_name not in qos_exp:
                                qos_exp[cls_name] = {}
                                qos_act[cls_name] = {}
                            qos_exp[cls_name][k] = v
                            qos_act[cls_name][k] = c_v
                else:
                    diffs.append(f"QoS {cls_name} removed")
                    risk_score += 30
                    qos_exp[cls_name] = cls_cfg
                    qos_act[cls_name] = None
            if qos_exp or qos_act:
                drift_details["qos_policy"] = {"expected": qos_exp, "actual": qos_act}
                    
        # Diffing logic for BGP
        if "bgp" in base and "bgp" in curr:
            bgp_exp = {}
            bgp_act = {}
            for k, v in base["bgp"].items():
                c_v = curr["bgp"].get(k)
                if c_v != v:
                    diffs.append(f"BGP {k} changed: {v} -> {c_v}")
                    risk_score += 50
                    bgp_exp[k] = v
                    bgp_act[k] = c_v
            if bgp_exp or bgp_act:
                drift_details["bgp"] = {"expected": bgp_exp, "actual": bgp_act}
                    
        risk_level = "HIGH" if risk_score > 35 else "MEDIUM" if risk_score > 15 else "LOW"
        if not diffs:
            risk_level = "NONE"
            
        from datetime import datetime
        return {
            "device_id": device_id,
            "drift_detected": len(diffs) > 0,
            "drift_score": min(risk_score / 100.0, 1.0),
            "changes": diffs,
            "drift_details": drift_details,
            "baseline": base,
            "current": curr,
            "risk": risk_level,
            "last_checked": datetime.now().isoformat(),
            "possible_impact": "VoIP degradation" if "priority" in str(diffs) else "Potential traffic profile mismatch" if diffs else "None"
        }

_config_manager = None
def get_config_manager() -> ConfigManager:
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager()
    return _config_manager
