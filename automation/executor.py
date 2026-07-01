"""
executor.py - Closed-Loop NOC Remediation Executor

Automates the execution of LLM-generated playbooks on the live network via
Docker commands to the FRR containers, effectively acting as an air-gapped
Netmiko/Nornir replacement.
"""

import subprocess
import time
from typing import Dict, Any, List

class NOCExecutor:
    def __init__(self):
        self.dry_run = False  # Set to True for safety if desired

    def execute_playbook(self, device_id: str, playbook_action: str, approval_required: bool = True) -> Dict[str, Any]:
        """
        Translates a natural language playbook action into concrete CLI commands
        and either stages them for approval or executes them on the target node.
        """
        print(f"[Executor] Triggered for {device_id}: {playbook_action} (approval_required={approval_required})")
        
        commands = self._map_action_to_cli(device_id, playbook_action)
        if not commands:
            return {
                "status": "skipped",
                "reason": "No automated CLI mapping found for this action.",
                "commands_run": []
            }
            
        results = []
        if approval_required:
            return {
                "status": "pending_approval",
                "reason": "Human-in-the-loop approval required before network execution.",
                "staged_commands": [f"docker exec clab-isro-noc-simulator-{device_id} {' '.join(cmd)}" for cmd in commands]
            }

        for cmd in commands:
            if self.dry_run:
                results.append(f"[DRY-RUN] Executed: {cmd}")
            else:
                try:
                    # e.g., cmd is a list like ["vtysh", "-c", "conf t", ...]
                    full_cmd = ["docker", "exec", f"clab-isro-noc-simulator-{device_id}"] + cmd
                    res = subprocess.run(full_cmd, capture_output=True, text=True, timeout=5)
                    if res.returncode == 0:
                        results.append(f"[SUCCESS] {cmd[1:] if len(cmd)>1 else cmd}")
                    else:
                        results.append(f"[FAILED] {cmd[1:] if len(cmd)>1 else cmd}: {res.stderr}")
                except Exception as e:
                    results.append(f"[ERROR] Execution failed: {e}")
                    
        return {
            "status": "executed",
            "commands_run": results
        }

    def _map_action_to_cli(self, device_id: str, action: str) -> List[List[str]]:
        """Maps natural language actions to FRR vtysh commands."""
        action_lower = action.lower()
        commands = []
        
        if "rate-limit" in action_lower or "bandwidth" in action_lower:
            # e.g. "Apply BE class rate-limit to 20Mbps"
            commands.append(["vtysh", "-c", "conf t", "-c", "interface GigabitEthernet0/0", "-c", "bandwidth 20000"])
            
        elif "shut" in action_lower and "bgp" in action_lower:
            # e.g. "Shutdown BGP peer to force reroute"
            commands.append(["vtysh", "-c", "conf t", "-c", "router bgp 65000", "-c", "neighbor 172.16.1.1 shutdown"])
            
        elif "clear bgp" in action_lower or "reset bgp" in action_lower:
            commands.append(["vtysh", "-c", "clear ip bgp * soft"])
            
        return commands

_executor = None
def get_executor() -> NOCExecutor:
    global _executor
    if _executor is None:
        _executor = NOCExecutor()
    return _executor
