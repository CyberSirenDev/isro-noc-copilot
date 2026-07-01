"""
causal_engine.py - Root Cause Analysis (Causal AI Layer)
"""

from typing import Dict, Any, List
import networkx as nx

class CausalEngine:
    def __init__(self):
        self.rules = self._init_causal_rules()
        self.graph = self._build_dynamic_graph()
        
    def _build_dynamic_graph(self) -> nx.DiGraph:
        """Dynamically build the network topology graph for correlation."""
        G = nx.DiGraph()
        try:
            from simulation.topology import get_topology
            topo = get_topology()
            for link in topo.links.values():
                G.add_edge(link.src_device, link.dst_device)
                G.add_edge(link.dst_device, link.src_device)
        except Exception:
            pass
        return G

    def _init_causal_rules(self) -> Dict[str, Dict[str, Any]]:
        return {
            "QoS policy mismatch": {
                "signals": ["qos", "drift", "priority", "drops", "error"],
                "base_prob": 78
            },
            "Backup traffic spike": {
                "signals": ["util", "utilization", "bulk", "congestion", "traffic"],
                "base_prob": 65
            },
            "Routing asymmetry": {
                "signals": ["asymmetry", "bgp", "tcp"],
                "base_prob": 40
            },
            "ISP path instability": {
                "signals": ["flap", "loss", "jitter", "latency", "bgp"],
                "base_prob": 85
            }
        }

    def infer_root_cause(self, signals: List[str], affected_devices: List[str] = None) -> List[Dict[str, Any]]:
        """
        Given a list of signals and affected devices, traverse the dynamic graph to 
        correlate the true root cause device (LCA), and evaluate causal rules.
        """
        results = []
        
        # ── Dynamic Graph Correlation (LCA) ──
        root_device = "Unknown"
        if affected_devices and len(affected_devices) > 1:
            try:
                # Find a common upstream neighbor that connects the affected devices
                # For simplicity, if multiple branches fail, check if they share a neighbor (e.g. hub-pe01)
                shared_neighbors = set(self.graph.neighbors(affected_devices[0]))
                for dev in affected_devices[1:]:
                    if dev in self.graph:
                        shared_neighbors.intersection_update(set(self.graph.neighbors(dev)))
                if shared_neighbors:
                    root_device = list(shared_neighbors)[0]
                    # Inject graph-correlated cause
                    results.append({
                        "cause": f"Correlated upstream failure at {root_device}",
                        "confidence": 95,
                        "matched_signals": [f"Graph analysis grouped {len(affected_devices)} affected sites to {root_device}"]
                    })
            except Exception as e:
                pass

        # ── Heuristic Causal Rules ──
        for cause, rule in self.rules.items():
            matches = sum(1 for s in signals if any(rs in s.lower() for rs in rule["signals"]))
            if matches > 0:
                confidence = min(99, rule["base_prob"] + (matches * 5))
                results.append({
                    "cause": cause,
                    "confidence": confidence,
                    "matched_signals": [s for s in signals if any(rs in s.lower() for rs in rule["signals"])]
                })
        
        results.sort(key=lambda x: x["confidence"], reverse=True)
        
        if not results:
            results.append({
                "cause": "Unknown network anomaly",
                "confidence": 35,
                "matched_signals": []
            })
            
        return results

_causal_engine = None
def get_causal_engine() -> CausalEngine:
    global _causal_engine
    if _causal_engine is None:
        _causal_engine = CausalEngine()
    return _causal_engine
