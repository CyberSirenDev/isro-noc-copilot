"""
playbooks.py - Automated Fault Playbooks
"""

FAULT_PLAYBOOKS = {
    "PROGRESSIVE_CONGESTION": {
        "root_cause": "Traffic volume on the affected link has been building steadily and is approaching interface saturation. Likely driven by bulk data transfers, backup jobs, or application traffic surge exceeding QoS policy limits.",
        "actions": [
            "Reroute high-volume VPN-CORP flows via secondary MPLS path through dc-p01",
            "Apply rate-limiting policy on non-priority (BE class) traffic on affected interface",
            "Contact application owner to defer non-critical bulk transfers",
            "Consider load-splitting across branch-to-hub redundant links if available",
        ],
        "urgency_map": {0.9: "CRITICAL", 0.7: "HIGH", 0.5: "MEDIUM", 0.0: "LOW"},
    },
    "BGP_ROUTE_FLAP": {
        "root_cause": "BGP session instability detected — keepalive failures or route policy mismatches causing repeated route withdrawal and re-advertisement. Downstream paths are rerouting through suboptimal paths increasing latency.",
        "actions": [
            "Check BGP session logs on affected CE router for NOTIFICATION messages",
            "Verify BGP keepalive timers and holdtime consistency between peers",
            "Apply route dampening policy to suppress repeated flapping prefixes",
            "Pre-position backup static routes in VRF as failsafe",
        ],
        "urgency_map": {0.8: "HIGH", 0.5: "MEDIUM", 0.0: "LOW"},
    },
    "MPLS_UNDERLAY_FAILURE": {
        "root_cause": "MPLS label distribution failure on the HUB→DC underlay link. LDP or RSVP-TE sessions have dropped, causing label switching interruption. All SD-WAN overlay tunnels traversing this path are degraded.",
        "actions": [
            "Check MPLS LDP session status on hub-pe01 and dc-p01 using 'show mpls ldp neighbor'",
            "Verify physical link state and error counters on GigabitEthernet1/0 (hub-pe01)",
            "Failover SD-WAN overlay tunnels to backup MPLS path or Internet breakout",
            "Escalate to carrier/SP for P-router investigation if underlay is provider-managed",
        ],
        "urgency_map": {0.8: "CRITICAL", 0.5: "HIGH", 0.0: "MEDIUM"},
    },
    "LATENCY_DRIFT": {
        "root_cause": "Progressive RTT increase detected on the branch link. Possible causes: upstream provider congestion, QoS misconfiguration, or early-stage physical layer degradation (fiber signal, transceiver).",
        "actions": [
            "Run extended ping tests and traceroute to isolate delay injection point",
            "Check interface error counters for CRC/input errors indicating physical issues",
            "Review QoS queue statistics for EF/AF41 class drops affecting sensitive traffic",
            "Contact upstream ISP/carrier to report latency SLA breach if provider-side",
        ],
        "urgency_map": {0.7: "HIGH", 0.4: "MEDIUM", 0.0: "LOW"},
    },
    "TUNNEL_DEGRADATION": {
        "root_cause": "IPSec tunnel packet loss detected. Possible causes: underlay congestion, MTU/fragmentation issues, rekey failure, or SA negotiation errors.",
        "actions": [
            "Check IPSec SA status and verify IKE phase 1/2 are ESTABLISHED",
            "Test path MTU to identify fragmentation — consider adjusting TCP MSS clamping",
            "Review IKE rekey logs for negotiation failures or mismatched proposals",
            "Monitor tunnel packet counters for progressive vs. bursty loss pattern",
        ],
        "urgency_map": {0.7: "HIGH", 0.4: "MEDIUM", 0.0: "LOW"},
    },
    "POLICY_DRIFT": {
        "root_cause": "SD-WAN controller has pushed a policy update that altered QoS DSCP remarking or traffic engineering parameters. Voice and video traffic may be receiving incorrect priority treatment.",
        "actions": [
            "Review SD-WAN controller audit log for recent policy push events",
            "Compare current QoS policy with last known-good configuration baseline",
            "Roll back policy to previous version from controller backup",
            "Validate EF/AF41 queue depth and drop statistics post-rollback",
        ],
        "urgency_map": {0.7: "HIGH", 0.4: "MEDIUM", 0.0: "LOW"},
    },
    "ANOMALY_DETECTED": {
        "root_cause": "Multivariate anomaly detected — multiple network metrics are simultaneously deviating from historical baselines in a correlated pattern. Root cause requires further investigation.",
        "actions": [
            "Review all device telemetry for the affected time window",
            "Check for recent configuration changes in change management log",
            "Correlate with application performance data from APM tools",
            "Initiate NOC incident ticket and begin systematic fault isolation",
        ],
        "urgency_map": {0.7: "HIGH", 0.4: "MEDIUM", 0.0: "LOW"},
    },
}
