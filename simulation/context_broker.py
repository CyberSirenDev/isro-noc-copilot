"""
context_broker.py - Centralized Context Intelligence Layer

Aggregates state from all platform modules (Graph, Events, Telemetry, Config)
into a unified context matrix for the LLM.
"""

from typing import Dict, Any
from datetime import datetime, timedelta
from simulation.event_bus import get_event_bus
from simulation.config_manager import get_config_manager
from llm.knowledge_graph import get_knowledge_graph

class ContextBroker:
    def __init__(self):
        self.eb = get_event_bus()
        self.cm = get_config_manager()
        self.kg = get_knowledge_graph()

    def get_unified_context(self, device_id: str) -> str:
        """
        Builds a comprehensive LLM context string encompassing:
        1. Graph Topology
        2. Real-Time Events (last 5 mins)
        3. Config Drift State
        4. Current Active Faults
        """
        context_parts = []
        
        # 1. Topology & Knowledge Graph
        context_parts.append(self.kg.get_device_subgraph(device_id))
        
        # 2. Config State
        drift = self.cm.get_drift(device_id)
        if drift and drift.get("drift_score", 0) > 0:
            context_parts.append(f"\n[CONFIG STATE]\nDevice {device_id} has a configuration drift score of {drift.get('drift_score')}%. Details: {drift.get('diff', 'unknown')}")
        else:
            context_parts.append(f"\n[CONFIG STATE]\nDevice {device_id} is 100% compliant with baseline.")
            
        # 3. Active Faults
        # Defer import to prevent circular dependency
        from backend.main import get_injector
        active_faults = get_injector().get_active_faults()
        if active_faults:
            fault_strs = [f"{f['fault']} (started {f['start_time']})" for f in active_faults]
            context_parts.append(f"\n[ACTIVE SIMULATOR FAULTS]\n{', '.join(fault_strs)}")
        else:
            context_parts.append("\n[ACTIVE SIMULATOR FAULTS]\nNone currently active.")
            
        # 4. Recent Event Bus History (Last 5 mins)
        five_mins_ago = datetime.now() - timedelta(minutes=5)
        recent_events = [e for e in self.eb.history_buffer 
                         if datetime.fromisoformat(e["timestamp"]) > five_mins_ago]
        
        # Filter for relevant events
        rel_events = []
        for e in recent_events:
            # If it's a fault injected/cleared, it's highly relevant
            if e["topic"].startswith("fault."):
                rel_events.append(f"{e['timestamp']} - {e['topic']}: {e['data']}")
        
        if rel_events:
            context_parts.append("\n[RECENT OPERATIONAL EVENTS (Last 5 mins)]\n" + "\n".join(rel_events))
            
        return "\n".join(context_parts)

# Singleton
_broker = None
def get_context_broker() -> ContextBroker:
    global _broker
    if _broker is None:
        _broker = ContextBroker()
    return _broker
