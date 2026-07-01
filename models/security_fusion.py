"""
security_fusion.py - Security Intelligence and Anomaly Correlation
"""

from typing import Dict, Any, List

class SecurityFusionEngine:
    def __init__(self):
        pass

    def analyze_anomaly(self, anomaly_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Takes raw anomaly data and correlates with security threats.
        """
        signals = anomaly_data.get("signals", [])
        
        is_high_traffic = any("util" in s.lower() for s in signals)
        is_many_connections = any("flow" in s.lower() or "session" in s.lower() for s in signals)
        
        possibilities = []
        correlation = ""
        recommendation = ""
        
        if is_high_traffic and not is_many_connections:
            possibilities = ["1. Backup operation", "2. Data exfiltration"]
            correlation = "Sustained high bandwidth from internal subnet"
            recommendation = "Investigate top talkers on interface"
        elif is_high_traffic and is_many_connections:
            possibilities = ["1. DDoS-like behavior", "2. Network scan", "3. P2P traffic"]
            correlation = "High flow count correlated with bandwidth spike"
            recommendation = "Apply flow-rate limiting and investigate source IPs"
        elif any("latency" in s.lower() for s in signals):
            possibilities = ["1. Malware beaconing", "2. Crypto-mining traffic", "3. Route hijack"]
            correlation = "Unusual latency patterns without bandwidth saturation"
            recommendation = "Check for C2 server connections in firewall logs"
        else:
            possibilities = ["1. Routine network anomaly", "2. Transient misconfiguration"]
            correlation = "Isolated metric deviation"
            recommendation = "Monitor for recurrence"
            
        return {
            "threat_detected": len(possibilities) > 0 and "Routine" not in possibilities[0],
            "possibilities": possibilities,
            "correlation": correlation,
            "recommendation": recommendation
        }

_security_fusion = None
def get_security_fusion() -> SecurityFusionEngine:
    global _security_fusion
    if _security_fusion is None:
        _security_fusion = SecurityFusionEngine()
    return _security_fusion
