"""
investigator.py - Autonomous Incident Investigation
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from simulation.digital_twin import get_digital_twin
from models.predictive_engine import get_engine
from models.causal_engine import get_causal_engine
from automation.executor import get_executor

class AutonomousInvestigator:
    def __init__(self):
        self.dt = get_digital_twin()
        self.engine = get_engine()
        self.causal = get_causal_engine()
        self.executor = get_executor()

    def investigate(self, query: str) -> dict:
        """
        Orchestrates an autonomous investigation based on operator query.
        """
        location = "network"
        try:
            from simulation.topology import get_topology
            topo = get_topology()
            for dev_id, dev in topo.devices.items():
                if dev_id.lower() in query.lower() or dev.site.lower() in query.lower():
                    location = dev_id
                    break
        except Exception:
            pass
        
        preds = [p for p in self.engine.predict_all() if location in p.affected_devices or location == "network"]
        
        evidence = []
        root_cause = "Unknown"
        confidence = 0
        urgency = "LOW"
        recommended = "Monitor situation"

        if preds:
            top_pred = preds[0]
            evidence = top_pred.evidence_chain
            
            causes = self.causal.infer_root_cause(
                signals=top_pred.contributing_signals,
                affected_devices=top_pred.affected_devices
            )
            
            urgency = top_pred.severity
            
            if causes:
                root_cause = causes[0]["cause"]
                # Blend dynamic predictive ML confidence with causal heuristic confidence
                confidence = round((causes[0]["confidence"] + (top_pred.confidence * 100)) / 2)
            else:
                confidence = round(top_pred.confidence * 100)
                
            from llm.playbooks import FAULT_PLAYBOOKS
            pb = FAULT_PLAYBOOKS.get(top_pred.fault_type)
            if pb:
                recommended = pb["actions"][0]
                
                # Execute remediation (with safety approval gate)
                exec_result = self.executor.execute_playbook(location, recommended, approval_required=True)
                if exec_result["status"] == "pending_approval":
                    evidence.append(f"⚠️ AUTOMATION PENDING APPROVAL. Staged Commands: {exec_result['staged_commands']}")
                elif exec_result["status"] == "executed":
                    evidence.append(f"Automated execution completed: {exec_result['commands_run']}")
                
        else:
            evidence = ["No active predictive alerts found for this location."]
            root_cause = "Normal Operations"
            confidence = 100

        return {
            "incident": f"Investigation for {location}",
            "evidence": evidence,
            "root_cause": root_cause,
            "recommended": recommended,
            "confidence": confidence,
            "urgency": urgency
        }

_investigator = None
def get_investigator() -> AutonomousInvestigator:
    global _investigator
    if _investigator is None:
        _investigator = AutonomousInvestigator()
    return _investigator
