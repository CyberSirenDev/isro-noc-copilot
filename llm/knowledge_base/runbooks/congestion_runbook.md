# Congestion Runbook — MPLS/SD-WAN Network

## RB-001: Progressive Interface Congestion on Branch-Hub Links

**Fault Type**: PROGRESSIVE_CONGESTION  
**Severity**: HIGH → CRITICAL  
**Affected Services**: VPN-CORP, VPN-VOICE  

### Symptoms
- Interface utilization trending above 75% and rising
- QoS EF/AF41 drop counters increasing
- Latency drift (+5–20ms) on affected branch-to-hub path
- VoIP MOS score degradation (below 3.5)
- SD-WAN controller reporting SLA violation imminent

### Diagnosis Steps

1. **Verify interface utilization trend**
   ```
   show interface GigabitEthernet0/0 | include rate|utilization
   show interface GigabitEthernet0/0 counters
   ```
   
2. **Check QoS queue statistics**
   ```
   show policy-map interface GigabitEthernet0/0
   ```
   Look for EF queue drops — if dropping, VoIP is already impacted.

3. **Identify top flows** (if NetFlow available)
   ```
   show ip cache flow | sort | head 20
   ```
   
4. **Check SD-WAN controller for traffic engineering options**
   - Log into SD-WAN controller
   - Navigate to: Policy → Traffic Engineering → Branch-2
   - Review active policy and available secondary paths

### Remediation Actions (in order)

**Immediate (< 2 minutes)**:
1. Apply rate-limiting on Best-Effort class:
   ```
   interface GigabitEthernet0/0
    service-policy output LIMIT-BE-20M
   ```

2. Redirect high-volume VPN-CORP flows via secondary MPLS path:
   - In SD-WAN controller: push policy update to reroute Branch-2 via Hub → DC alternative path

3. Contact application team: request deferral of batch transfers/backups

**Short-term (< 30 minutes)**:
- Review traffic patterns for past 7 days to identify root cause
- Evaluate permanent bandwidth upgrade if utilization consistently >70%
- Add MPLS TE tunnel with bandwidth reservation for VoIP (EF class)

### Recovery Criteria
- Interface utilization < 65% sustained for 15 minutes
- QoS EF/AF41 drop rate = 0
- VoIP MOS > 4.0
- SD-WAN SLA metrics green across all services

### Escalation
- If remediation steps fail after 30 minutes: escalate to Network Architect
- If carrier circuit issue suspected: open P1 ticket with ISP/SP

---

## RB-002: Hub Aggregation Congestion

When multiple branches simultaneously saturate the hub-pe01 uplinks:
- Total hub uplink capacity: 1 Gbps (GigabitEthernet1/0 to dc-p01)
- Aggregate branch load: up to 265 Mbps (br1: 100, br2: 100, br3: 65)
- Risk threshold: >700 Mbps aggregate throughput on hub

Remediation: Load-balance high-volume flows directly to dc-pe01 via IPSec bypass tunnel.
