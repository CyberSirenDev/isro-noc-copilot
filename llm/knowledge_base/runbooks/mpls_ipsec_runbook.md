# MPLS and IPSec Tunnel Runbooks

## RB-004: MPLS Underlay Failure

**Fault Type**: MPLS_UNDERLAY_FAILURE  
**Severity**: CRITICAL  
**Affected Services**: All VPNs (VPN-CORP, VPN-VOICE, VPN-MGMT)

### Symptoms
- LDP session drops on hub-pe01 ↔ dc-p01 link
- OSPF adjacency lost on same link
- All branch SD-WAN tunnels reporting packet loss
- Syslog: `%MPLS-3-LDP_SESSION_DOWN: LDP Session X.X.X.X is down`

### Diagnosis
1. Verify LDP sessions: `show mpls ldp neighbor`
2. Check physical link: `show interface GigabitEthernet1/0`
3. Verify OSPF adjacency: `show ip ospf neighbor`
4. Check label forwarding: `show mpls forwarding-table`

### Remediation
1. Restart LDP: `clear mpls ldp neighbor X.X.X.X`
2. Check and fix underlay physical connectivity
3. Failover SD-WAN tunnels to backup path
4. Configure LDP session protection for future resilience

---

## RB-005: IPSec Tunnel Degradation

**Fault Type**: TUNNEL_DEGRADATION  
**Affected**: Branch-to-Hub VPN connectivity

### Symptoms
- Packet loss > 2% on tunnel
- Jitter > 10ms on VoIP flows
- IKE rekey failures in logs

### Diagnosis
1. Check SA status: `show crypto ipsec sa`
2. Check IKE phase 1: `show crypto isakmp sa`
3. Test underlay MTU: `ping X.X.X.X df-bit size 1500`

### Remediation
1. Clear and rebuild SA: `clear crypto sa peer X.X.X.X`
2. Adjust MSS: `ip tcp adjust-mss 1350` on tunnel interface
3. Check IKE proposal consistency between peers
